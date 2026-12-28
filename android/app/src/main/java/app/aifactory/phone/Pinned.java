package app.aifactory.phone;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/**
 * Encrypted requests to one computer, known by its certificate instead of by a name. A computer
 * with another certificate is refused before anything is sent to it.
 */
final class Pinned {
    /** The computer that answered isn't the one that was meant. */
    static final class WrongComputer extends IOException {
        WrongComputer() { super("Another computer answered"); }
    }

    /** What the computer said when it refused, ready to show. */
    static final class Refused extends IOException {
        final int status;
        Refused(int status, String message) { super(message); this.status = status; }
    }

    interface Check { boolean isRight(byte[] certificate); }

    static final class Paired {
        final String token;
        final String fingerprint;
        Paired(String token, String fingerprint) { this.token = token; this.fingerprint = fingerprint; }
    }

    private Pinned() {}

    /** Trade a code for a token. The secret half only leaves after the certificate was checked. */
    static Paired pair(String origin, String code, String phoneName) throws IOException {
        String letters = code.substring(0, Pairing.NAME_LETTERS);
        String[] seen = new String[1];
        HttpsURLConnection call = open(origin + "/api/pair", certificate -> {
            seen[0] = Pairing.fingerprint(certificate);
            return Pairing.same(Pairing.certificateLetters(certificate), letters);
        });
        try {
            byte[] body = ("{\"code\":" + Pairing.quoted(code.substring(Pairing.NAME_LETTERS))
                    + ",\"name\":" + Pairing.quoted(phoneName) + "}").getBytes(StandardCharsets.UTF_8);
            call.setRequestMethod("POST");
            call.setDoOutput(true);
            call.setFixedLengthStreamingMode(body.length);
            call.setRequestProperty("Content-Type", "application/json");
            connect(call);
            try (OutputStream out = call.getOutputStream()) { out.write(body); }
            String token = field(answer(call), "token");
            if (token == null || !token.matches("[A-Za-z0-9_-]{20,100}")) throw new IOException("No token");
            return new Paired(token, seen[0]);
        } finally {
            call.disconnect();
        }
    }

    /** Copy a file from the factory, such as a skill, into `out`. */
    static void download(String origin, String path, String token, String cookie, String fingerprint,
                         OutputStream out, int limit) throws IOException {
        HttpsURLConnection call = open(origin + path, isPaired(fingerprint));
        try {
            call.setRequestProperty("Cookie", cookie + "=" + token);
            connect(call);
            if (call.getResponseCode() != 200) answer(call);
            copy(call, out, limit);
        } finally {
            call.disconnect();
        }
    }

    /** The same from the factory inside this app, which only answers on the phone itself. */
    static void downloadLocal(String address, String cookie, OutputStream out, int limit) throws IOException {
        if (!address.startsWith("http://127.0.0.1:")) throw new IOException("Not this phone");
        HttpURLConnection call = (HttpURLConnection) new URL(address).openConnection();
        try {
            call.setConnectTimeout(5_000);
            call.setReadTimeout(20_000);
            call.setInstanceFollowRedirects(false);
            call.setRequestProperty("Cookie", cookie);
            if (call.getResponseCode() != 200) throw new IOException("Refused");
            copy(call, out, limit);
        } finally {
            call.disconnect();
        }
    }

    private static void copy(HttpURLConnection call, OutputStream out, int limit) throws IOException {
        try (InputStream in = call.getInputStream()) {
            byte[] part = new byte[8192];
            int total = 0;
            for (int n; (n = in.read(part)) > 0; ) {
                total += n;
                if (total > limit) throw new IOException("Too big");
                out.write(part, 0, n);
            }
        }
    }

    static Check isPaired(String fingerprint) {
        return certificate -> Pairing.same(Pairing.fingerprint(certificate), fingerprint);
    }

    private static void connect(HttpsURLConnection call) throws IOException {
        try {
            call.connect();
        } catch (IOException problem) {
            throw wrongOr(problem);
        }
    }

    private static IOException wrongOr(IOException problem) {
        for (Throwable cause = problem; cause != null; cause = cause.getCause()) {
            if (cause instanceof CertificateException) return new WrongComputer();
        }
        return problem;
    }

    /** Knows no certificate but the one that `check` accepts. */
    private static SSLSocketFactory only(Check check) throws GeneralSecurityException {
        X509TrustManager onlyThisOne = new X509TrustManager() {
            @Override public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
                if (chain == null || chain.length == 0 || !check.isRight(chain[0].getEncoded())) {
                    throw new CertificateException("Not the paired computer");
                }
            }
            @Override public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
                throw new CertificateException("Not used");
            }
            @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        };
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(null, new TrustManager[] {onlyThisOne}, null);
        return context.getSocketFactory();
    }

    /** An encrypted connection to the paired computer, for Tunnel.java. */
    static Socket connect(String host, int port, String fingerprint) throws IOException {
        SSLSocket socket = null;
        boolean ready = false;
        try {
            socket = (SSLSocket) only(isPaired(fingerprint)).createSocket();
            socket.setTcpNoDelay(true);
            socket.setKeepAlive(true);
            socket.connect(new InetSocketAddress(host, port), 10_000);
            socket.setSoTimeout(10_000);
            socket.startHandshake();
            socket.setSoTimeout(0); // an answer may take its time
            ready = true;
            return socket;
        } catch (GeneralSecurityException e) {
            throw new IOException(e);
        } catch (IOException problem) {
            throw wrongOr(problem);
        } finally {
            if (!ready && socket != null) socket.close();
        }
    }

    private static HttpsURLConnection open(String address, Check check) throws IOException {
        try {
            HttpsURLConnection call = (HttpsURLConnection) new URL(address).openConnection();
            call.setSSLSocketFactory(only(check));
            // The certificate itself was checked, which says more than a name would.
            call.setHostnameVerifier((host, session) -> true);
            call.setConnectTimeout(10_000);
            call.setReadTimeout(20_000);
            call.setInstanceFollowRedirects(false);
            call.setUseCaches(false);
            return call;
        } catch (GeneralSecurityException e) {
            throw new IOException(e);
        }
    }

    private static String answer(HttpsURLConnection call) throws IOException {
        int status = call.getResponseCode();
        InputStream in = status < 400 ? call.getInputStream() : call.getErrorStream();
        String text = in == null ? "" : read(in);
        if (status == 200) return text;
        String detail = field(text, "detail");
        throw new Refused(status, detail != null ? detail : "The computer answered with error " + status + ".");
    }

    private static String read(InputStream in) throws IOException {
        try (InputStream open = in; ByteArrayOutputStream all = new ByteArrayOutputStream()) {
            byte[] part = new byte[1024];
            for (int n; (n = open.read(part)) > 0 && all.size() < 20_000; ) all.write(part, 0, n);
            return all.toString("UTF-8");
        }
    }

    /** One text field of a small JSON answer from the factory. */
    static String field(String json, String name) {
        Matcher found = Pattern.compile("\"" + name + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"").matcher(json);
        return found.find() ? found.group(1).replace("\\\"", "\"").replace("\\\\", "\\") : null;
    }
}
