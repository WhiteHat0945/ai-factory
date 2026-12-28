package app.aifactory.phone;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import java.io.ByteArrayInputStream;
import java.io.EOFException;
import java.nio.charset.StandardCharsets;
import org.junit.Assert;
import org.junit.Test;

public class TunnelTest {
    private static final String ASK = "GET /api/chats HTTP/1.1\r\nHost: 127.0.0.1:5\r\n";

    private static ByteArrayInputStream bytes(String text) {
        return new ByteArrayInputStream(text.getBytes(StandardCharsets.ISO_8859_1));
    }

    @Test public void readsOneRequestAfterTheOther() throws Exception {
        ByteArrayInputStream in = bytes(ASK + "\r\n" + "POST / HTTP/1.1\r\n\r\n");
        assertEquals(ASK + "\r\n", Tunnel.readHead(in));
        assertEquals("POST / HTTP/1.1\r\n\r\n", Tunnel.readHead(in));
        assertNull(Tunnel.readHead(in));
        Assert.assertThrows(EOFException.class, () -> Tunnel.readHead(bytes(ASK)));
    }

    @Test public void changesOnlyTheCookie() {
        assertEquals(ASK + "Cookie: real=2\r\n\r\n",
                Tunnel.withRealCookie(ASK + "cookie: a=b; factory=1\r\n\r\n", "factory=1", "real=2"));
        assertNull(Tunnel.withRealCookie(ASK + "\r\n", "factory=1", "real=2"));
        assertNull(Tunnel.withRealCookie(ASK + "Cookie: factory=12\r\n\r\n", "factory=1", "real=2"));
        assertNull(Tunnel.withRealCookie(ASK + "X: factory=1\r\n\r\n", "factory=1", "real=2"));
    }

    @Test public void knowsHowMuchFollows() {
        assertEquals(0, Tunnel.bodyLength(ASK + "\r\n"));
        assertEquals(12, Tunnel.bodyLength(ASK + "Content-Length: 12\r\n\r\n"));
        assertEquals(-1, Tunnel.bodyLength(ASK + "Content-Length: 1\r\ncontent-length: 2\r\n\r\n"));
        assertEquals(-1, Tunnel.bodyLength(ASK + "Content-Length: -1\r\n\r\n"));
        assertEquals(-1, Tunnel.bodyLength(ASK + "Transfer-Encoding: chunked\r\n\r\n"));
    }
}
