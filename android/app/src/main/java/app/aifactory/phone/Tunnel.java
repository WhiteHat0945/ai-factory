package app.aifactory.phone;

import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The way from the page to a paired computer. The page asks an address on this phone, and every
 * request goes on through an encrypted connection to the one computer with the right certificate.
 *
 * Android's browser part could connect by itself, but it knows no certificate that a home computer
 * made, asks again for every connection, and now and then never finishes. Here the certificate is
 * checked before anything is sent. The phone's token is added here too, so the page never has it.
 * Other apps can knock on the address on this phone, but nothing goes through without the secret.
 */
final class Tunnel implements Closeable {
    interface Alarm { void wrongComputer(); }

    private static final int MOST_HEAD = 32_000;

    final String origin;
    private final URI computer;
    private final String fingerprint;
    private final String shown; // the cookie that the page has
    private final String real; // the cookie that the computer wants
    private final Alarm alarm;
    private final ServerSocket door;
    private final Set<Socket> open = ConcurrentHashMap.newKeySet();
    private final ExecutorService threads = Executors.newCachedThreadPool();
    private volatile boolean closed;

    Tunnel(String computer, String fingerprint, String shown, String real, Alarm alarm) throws IOException {
        this.computer = URI.create(computer);
        this.fingerprint = fingerprint;
        this.shown = shown;
        this.real = real;
        this.alarm = alarm;
        door = new ServerSocket(0, 50, InetAddress.getByAddress(new byte[] {127, 0, 0, 1}));
        origin = "http://127.0.0.1:" + door.getLocalPort();
        threads.execute(this::welcome);
    }

    private void welcome() {
        while (!closed) {
            try {
                Socket page = door.accept();
                open.add(page);
                threads.execute(() -> serve(page));
            } catch (IOException | RuntimeException e) {
                if (closed) return; // else one visitor less, and the door stays open
            }
        }
    }

    /** One connection of the page: read each request, and let the answers through as they are. */
    private void serve(Socket page) {
        Socket far = null;
        try {
            InputStream asks = page.getInputStream();
            for (String head; (head = readHead(asks)) != null; ) {
                String passed = withRealCookie(head, shown, real);
                long body = bodyLength(head);
                if (passed == null || body < 0) {
                    page.getOutputStream().write(("HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n"
                            + "Connection: close\r\n\r\n").getBytes(StandardCharsets.ISO_8859_1));
                    return;
                }
                if (far == null) {
                    far = Pinned.connect(computer.getHost(), computer.getPort(), fingerprint);
                    open.add(far);
                    if (closed) return;
                    Socket from = far;
                    threads.execute(() -> answers(from, page));
                }
                OutputStream out = far.getOutputStream();
                out.write(passed.getBytes(StandardCharsets.ISO_8859_1));
                copy(asks, out, body);
                out.flush();
            }
        } catch (Pinned.WrongComputer e) {
            if (!closed) alarm.wrongComputer();
        } catch (IOException | RuntimeException e) {
            // The page sees a broken connection and says so itself.
        } finally {
            shut(page);
            shut(far);
        }
    }

    private void answers(Socket far, Socket page) {
        try {
            InputStream in = far.getInputStream();
            OutputStream out = page.getOutputStream();
            byte[] part = new byte[16_384];
            for (int n; (n = in.read(part)) > 0; ) out.write(part, 0, n); // at once, since answers come word by word
        } catch (IOException e) {
            // closed below
        } finally {
            shut(far);
            shut(page);
        }
    }

    private void shut(Socket socket) {
        if (socket == null) return;
        open.remove(socket);
        try { socket.close(); } catch (IOException e) { /* it's gone already */ }
    }

    @Override
    public void close() {
        closed = true;
        try { door.close(); } catch (IOException e) { /* it's gone already */ }
        // Saying goodbye to the computer is a network call, which Android doesn't allow just anywhere.
        threads.execute(() -> open.forEach(this::shut));
        threads.shutdown();
    }

    // ---- The little that has to be understood of a request ----

    /** The first lines of a request with the empty one after them, or null at a proper end. */
    static String readHead(InputStream in) throws IOException {
        ByteArrayOutputStream head = new ByteArrayOutputStream();
        int ends = 0; // how much of "\r\n\r\n" was just seen
        while (ends < 4) {
            int next = in.read();
            if (next < 0) {
                if (head.size() == 0) return null;
                throw new EOFException();
            }
            head.write(next);
            ends = next == (ends % 2 == 0 ? '\r' : '\n') ? ends + 1 : next == '\r' ? 1 : 0;
            if (head.size() > MOST_HEAD) throw new IOException("Too long");
        }
        return head.toString("ISO-8859-1");
    }

    /** The same request with the computer's cookie in place of the page's, or null without the right one. */
    static String withRealCookie(String head, String shown, String real) {
        StringBuilder out = new StringBuilder();
        boolean known = false;
        for (String line : head.substring(0, head.length() - 2).split("\r\n")) {
            if (!line.toLowerCase(Locale.ROOT).startsWith("cookie:")) { out.append(line).append("\r\n"); continue; }
            for (String cookie : line.substring("cookie:".length()).split(";")) known |= Pairing.same(cookie.trim(), shown);
        }
        return known ? out.append("Cookie: ").append(real).append("\r\n\r\n").toString() : null;
    }

    /** How many bytes follow the first lines, or -1 when that isn't clear. */
    static long bodyLength(String head) {
        long length = 0;
        boolean said = false;
        for (String line : head.split("\r\n")) {
            String small = line.toLowerCase(Locale.ROOT);
            if (small.startsWith("transfer-encoding:")) return -1;
            if (!small.startsWith("content-length:")) continue;
            String number = line.substring("content-length:".length()).trim();
            if (said || !number.matches("[0-9]{1,12}")) return -1;
            said = true;
            length = Long.parseLong(number);
        }
        return length;
    }

    private static void copy(InputStream in, OutputStream out, long count) throws IOException {
        byte[] part = new byte[16_384];
        while (count > 0) {
            int n = in.read(part, 0, (int) Math.min(part.length, count));
            if (n < 0) throw new EOFException();
            out.write(part, 0, n);
            count -= n;
        }
    }
}
