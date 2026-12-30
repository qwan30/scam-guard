package sentinel;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.Base64;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.ImportAutoConfiguration;
import org.springframework.boot.jackson2.autoconfigure.Jackson2AutoConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

@WebMvcTest(MetricsController.class)
@ImportAutoConfiguration(Jackson2AutoConfiguration.class)
@Import({SecurityConfig.class, CoreMetrics.class})
class MetricsHttpTest {
    @Autowired MockMvc mvc;
    @Autowired CoreMetrics metrics;

    @DynamicPropertySource
    static void jwtKey(DynamicPropertyRegistry properties) {
        properties.add("WALLET_JWT_KEY", () -> Base64.getEncoder().encodeToString(new byte[32]));
    }

    @Test
    void metricsIsPublicAndUsesBoundedLabels() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setMethod("GET");
        MockHttpServletResponse response = new MockHttpServletResponse();
        metrics.preHandle(request, response, this);
        metrics.afterCompletion(request, response, this, null);
        mvc.perform(get("/actuator/metrics"))
                .andExpect(status().isOk())
                .andExpect(content().contentType("text/plain;version=0.0.4"))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("core_requests_total")))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("# TYPE core_request_duration_seconds histogram")))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("core_request_duration_seconds_bucket")));
    }

    @Test
    void unknownMethodsCollapseToOther() throws Exception {
        CoreMetrics metrics = new CoreMetrics();
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setMethod("TRACE");
        MockHttpServletResponse response = new MockHttpServletResponse();
        metrics.preHandle(request, response, this);
        metrics.afterCompletion(request, response, this, null);
        org.junit.jupiter.api.Assertions.assertTrue(metrics.prometheus().contains("method=\"OTHER\""));
    }
}
