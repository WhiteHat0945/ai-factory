package app.aifactory.phone;

import java.io.UnsupportedEncodingException;
import java.math.BigInteger;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/**
 * The sums behind connecting to a computer. Plain Java, so they can be tested without Android.
 * They have to give the same answers as backend/phone.py.
 */
final class Pairing {
    static final int PORT = 8443;
    static final int NAME_LETTERS = 10; // the part of a code that stands for the computer
    static final int SECRET_LETTERS = 6; // the part that works once
    private static final String LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";

    private Pairing() {}

    /** "192.168.1.20" becomes "https://192.168.1.20:8443". Returns null for anything odd. */
    static String origin(String typed) {
        String text = typed.trim();
        String low = text.toLowerCase(Locale.ROOT);
        if (low.startsWith("https://")) text = text.substring(8);
        else if (low.contains("://")) return null; // plain http is never used
        if (text.endsWith("/")) text = text.substring(0, text.length() - 1);
        try {
            URI uri = new URI("https://" + text);
            String host = uri.getHost();
            int port = uri.getPort() == -1 ? PORT : uri.getPort();
            boolean onlyHost = uri.getRawUserInfo() == null && uri.getRawQuery() == null
                    && uri.getRawFragment() == null && (uri.getRawPath() == null || uri.getRawPath().isEmpty());
            if (host == null || !onlyHost || port < 1 || port > 65535) return null;
            return "https://" + host.toLowerCase(Locale.ROOT) + ":" + port;
        } catch (URISyntaxException e) {
            return null;
        }
    }

    /** The 16 letters of a code, or null when it can't be one. */
    static String tidyCode(String typed) {
        String code = typed.toUpperCase(Locale.ROOT).replaceAll("[\\s-]", "")
                .replace('O', '0').replace('I', '1').replace('L', '1');
        if (code.length() != NAME_LETTERS + SECRET_LETTERS) return null;
        for (char letter : code.toCharArray()) if (LETTERS.indexOf(letter) < 0) return null;
        return code;
    }

    static String fingerprint(byte[] certificate) {
        try {
            StringBuilder text = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(certificate)) {
                text.append(String.format(Locale.ROOT, "%02x", b));
            }
            return text.toString();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The ten letters that stand for a certificate, slow to work out on purpose. */
    static String certificateLetters(byte[] certificate) {
        try {
            PBEKeySpec spec = new PBEKeySpec(fingerprint(certificate).toCharArray(),
                    "ai-factory-pair-v1".getBytes(StandardCharsets.UTF_8), 200_000, 256);
            byte[] raw = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            BigInteger number = new BigInteger(1, raw);
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < NAME_LETTERS; i++) {
                text.append(LETTERS.charAt(number.shiftRight(5 * i).intValue() & 31));
            }
            return text.toString();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    static boolean same(String one, String other) {
        return MessageDigest.isEqual(one.getBytes(StandardCharsets.UTF_8), other.getBytes(StandardCharsets.UTF_8));
    }

    /** The name in a download's "Content-Disposition" header, without anything a file name can't hold. */
    static String fileName(String disposition) {
        String name = null;
        Matcher full = Pattern.compile("filename\\*=UTF-8''([^;\\s]+)", Pattern.CASE_INSENSITIVE)
                .matcher(disposition == null ? "" : disposition);
        if (full.find()) {
            try {
                name = URLDecoder.decode(full.group(1).replace("+", "%2B"), "UTF-8");
            } catch (UnsupportedEncodingException | IllegalArgumentException e) {
                // use the plain name below
            }
        }
        if (name == null) {
            Matcher plain = Pattern.compile("filename=\"([^\"]+)\"", Pattern.CASE_INSENSITIVE)
                    .matcher(disposition == null ? "" : disposition);
            if (plain.find()) name = plain.group(1);
        }
        name = name == null ? "" : name.replaceAll("[\\p{Cntrl}/\\\\:*?\"<>|]", "_").trim();
        return name.isEmpty() || name.startsWith(".") ? "skill.txt" : name;
    }

    /** A text as a JSON string. */
    static String quoted(String text) {
        StringBuilder json = new StringBuilder("\"");
        for (char c : text.toCharArray()) {
            if (c == '"' || c == '\\') json.append('\\').append(c);
            else if (c < 32 || c > 126) json.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
            else json.append(c);
        }
        return json.append('"').toString();
    }
}
