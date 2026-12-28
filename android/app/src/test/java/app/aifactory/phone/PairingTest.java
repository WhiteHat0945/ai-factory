package app.aifactory.phone;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import java.nio.charset.StandardCharsets;
import org.junit.Test;

public class PairingTest {
    @Test public void addresses() {
        assertEquals("https://192.168.1.20:8443", Pairing.origin(" 192.168.1.20 "));
        assertEquals("https://192.168.1.20:9000", Pairing.origin("https://192.168.1.20:9000/"));
        assertEquals("https://my-pc.local:8443", Pairing.origin("My-PC.local"));
        for (String bad : new String[] {"", "http://192.168.1.20", "javascript:alert(1)", "a b", "1.2.3.4/x",
                "me:secret@1.2.3.4", "1.2.3.4:99999", "1.2.3.4?x", "1.2.3.4#x", "file:///etc/passwd"}) {
            assertNull(bad, Pairing.origin(bad));
        }
    }

    @Test public void codes() {
        assertEquals("0123456789ABCDEF", Pairing.tidyCode(" o123-4567 89ab-cdef"));
        assertEquals("1111111111111111", Pairing.tidyCode("ilIL-1111-1111-1111"));
        for (String bad : new String[] {"", "ABCD", "UUUU-UUUU-UUUU-UUUU", "0123-4567-89AB-CDEF-0"}) {
            assertNull(bad, Pairing.tidyCode(bad));
        }
    }

    /** The same example is worked out in tests/test_phone.py. */
    @Test public void lettersMatchThePythonSide() {
        assertEquals("9QEVSM3F4N", Pairing.certificateLetters("an example certificate".getBytes(StandardCharsets.UTF_8)));
    }

    @Test public void json() {
        assertEquals("\"a\\\"b\\\\c\\u000a\\u00e9\"", Pairing.quoted("a\"b\\c\né"));
        assertEquals("x\"y", Pinned.field("{\"detail\": \"x\\\"y\"}", "detail"));
        assertNull(Pinned.field("{}", "token"));
    }
}
