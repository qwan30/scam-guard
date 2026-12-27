package sentinel;

import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.text.Normalizer;
import java.util.Locale;
import java.util.regex.Pattern;

final class CheckSignals {
    private static final Pattern LINK = Pattern.compile("\\b(?:https?://|www\\.)[a-z0-9]");
    private static final Pattern PASSWORD = Pattern.compile("\\b(?:mat khau|password|ma pin)\\b");
    private static final Pattern OTP = Pattern.compile("\\b(?:o ?t ?p|ma xac thuc|ma xac minh|one time password)\\b");
    private static final Pattern OTP_TOPIC = Pattern.compile(
            "(?:bai (?:hoc|giang)|tim hieu)(?: ve)? " + OTP.pattern());
    private static final Pattern CLAUSE = Pattern.compile("[.!?;\\r\\n]+");
    private static final Pattern DEPOSIT = Pattern.compile("(?U)\\b(?:đặt|dat|tiền|tien|gửi|gui)\\s+(?:cọc|coc)\\b");
    private static final Pattern STRANGER = Pattern.compile(
            "(?U)\\b(?:người|nguoi)\\s+(?:lạ|la|(?:mới|moi|chưa|chua)\\s+quen)\\b");
    private static final Pattern TRANSFER = Pattern.compile("\\b(?:chuyen (?:tien|khoan|[0-9]+)|gui tien|transfer)\\b");
    private static final Pattern URGENCY = Pattern.compile("\\b(?:khan cap|ngay lap tuc|urgent|chuyen (?:tien|khoan) (?:gap|ngay))\\b");
    private static final Pattern DIRECT = Pattern.compile("(?U)\\b(?:chuyển|chuyen)\\s+(?:gấp|gap|ngay)\\b");
    private static final Pattern RUSH = Pattern.compile("(?U)\\bgấp\\b");
    private static final Pattern WARNING = Pattern.compile("\\b(?:khong|dung (?:bao gio|gui|dat coc|chia se|cung cap)|canh bao|never|do not)\\b");

    private CheckSignals() {}

    static ObjectNode extract(String text) {
        var result = JsonNodeFactory.instance.objectNode();
        var codes = result.putArray("codes");
        if (text == null) return result.put("uncertain", false);
        if (text.length() > 8192 || text.codePointCount(0, text.length()) > 4096) {
            throw new Fault("MALFORMED_REQUEST");
        }
        var folded = new StringBuilder();
        boolean uncertain = false;
        boolean visible = false;
        boolean latin = false;
        var plain = Normalizer.normalize(text, Normalizer.Form.NFKD).toLowerCase(Locale.ROOT);
        for (int i = 0; i < plain.length();) {
            int cp = plain.codePointAt(i);
            i += Character.charCount(cp);
            int type = Character.getType(cp);
            if (type == Character.SURROGATE || (type == Character.CONTROL && !Character.isWhitespace(cp))) {
                throw new Fault("MALFORMED_REQUEST");
            }
            if (type == Character.FORMAT) {
                uncertain = true;
                continue;
            }
            if (type == Character.NON_SPACING_MARK) continue;
            if (!Character.isWhitespace(cp)) visible = true;
            if (cp == 'đ') cp = 'd';
            if (cp >= 'a' && cp <= 'z') latin = true;
            else if (Character.isLetter(cp)) uncertain = true;
            folded.appendCodePoint(cp);
        }
        if (!visible) throw new Fault("MALFORMED_REQUEST");
        var words = folded.toString().replaceAll("[^a-z0-9]+", " ");
        if (PASSWORD.matcher(words).find()) codes.add("PASSWORD");
        if (OTP.matcher(words).find()) codes.add("OTP");
        var composed = Normalizer.normalize(plain, Normalizer.Form.NFC);
        boolean direct = DIRECT.matcher(composed).find();
        boolean strangerDeposit = CLAUSE.splitAsStream(composed)
                .anyMatch(part -> DEPOSIT.matcher(part).find() && STRANGER.matcher(part).find());
        if (direct || strangerDeposit || TRANSFER.matcher(words).find()) codes.add("TRANSFER");
        if (direct || URGENCY.matcher(words).find() || RUSH.matcher(composed).find()) codes.add("URGENCY");
        if (LINK.matcher(folded).find()) codes.add("LINK");
        return result.put("uncertain", uncertain || !latin || WARNING.matcher(words).find()
                || OTP_TOPIC.matcher(words.strip()).matches());
    }
}
