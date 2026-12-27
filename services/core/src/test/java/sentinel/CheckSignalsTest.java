package sentinel;

import java.text.Normalizer;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class CheckSignalsTest {
    @Test
    void emitsOnlyDistinctSafeCodes() {
        var message = "Khẩn cấp, chuyển khoản 5.000.000đ. Gửi OTP 123456, mật khẩu và OTP qua https://x.invalid/private";
        var result = CheckSignals.extract(message);
        assertEquals(2, result.size());
        assertEquals("[\"PASSWORD\",\"OTP\",\"TRANSFER\",\"URGENCY\",\"LINK\"]", result.path("codes").toString());
        assertEquals("false", result.path("uncertain").toString());
        assertEquals(result, CheckSignals.extract(Normalizer.normalize(message, Normalizer.Form.NFD)));
    }

    @Test
    void handlesUnaccentedAndDisguisedRequests() {
        var result = CheckSignals.extract("Chuyen tien gap, gui Ｏ\u200bＴＰ!");
        assertEquals("[\"OTP\",\"TRANSFER\",\"URGENCY\"]", result.path("codes").toString());
        assertTrue(result.path("uncertain").asBoolean());
        assertTrue(CheckSignals.extract("ОTP").path("uncertain").asBoolean());
        assertTrue(CheckSignals.extract("Không chia sẻ OTP").path("uncertain").asBoolean());
    }

    @Test
    void respectsWordsAndMissingContent() {
        assertTrue(CheckSignals.extract("Chuyện gặp bạn ngày mai").path("codes").isEmpty());
        assertEquals("[\"TRANSFER\",\"URGENCY\"]", CheckSignals.extract("Chuyển gấp!").path("codes").toString());
        assertTrue(CheckSignals.extract("hotpot transferable passwordless").path("codes").isEmpty());
        assertFalse(CheckSignals.extract("Hẹn bạn ở nhà ga").path("uncertain").asBoolean());
        assertTrue(CheckSignals.extract("🔥").path("uncertain").asBoolean());
        assertTrue(CheckSignals.extract(null).path("codes").isEmpty());
        assertFalse(CheckSignals.extract(null).path("uncertain").asBoolean());
    }

    @Test
    void inputBoundCountsCodePointsAndRejectsInvalidUtf16() {
        assertDoesNotThrow(() -> CheckSignals.extract("🙂".repeat(4096)));
        for (var bad : new String[]{"", "\t\u00a0\u200b", "a\0b", "\udc00", "\ud800", "🙂".repeat(4097)}) {
            assertEquals("MALFORMED_REQUEST", assertThrows(Fault.class, () -> CheckSignals.extract(bad)).code());
        }
    }
}
