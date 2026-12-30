package sentinel;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.ImportAutoConfiguration;
import org.springframework.boot.jackson2.autoconfigure.Jackson2AutoConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import java.util.Base64;

@WebMvcTest(HealthController.class)
@ImportAutoConfiguration(Jackson2AutoConfiguration.class)
@Import(SecurityConfig.class)
class HealthHttpTest {
    @Autowired MockMvc mvc;
    @MockitoBean JdbcTemplate db;
    @MockitoBean Problems problems;

    @DynamicPropertySource
    static void jwtKey(DynamicPropertyRegistry properties) {
        properties.add("WALLET_JWT_KEY", () -> Base64.getEncoder().encodeToString(new byte[32]));
    }

    @Test
    void healthIsPublicAndReportsDatabase() throws Exception {
        when(db.queryForObject("select 1", Integer.class)).thenReturn(1);
        mvc.perform(get("/actuator/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"))
                .andExpect(jsonPath("$.checks.database").value("UP"));
    }

    @Test
    void healthReportsUnavailableDatabase() throws Exception {
        when(db.queryForObject("select 1", Integer.class)).thenThrow(new org.springframework.dao.DataAccessResourceFailureException("offline"));
        mvc.perform(get("/actuator/health"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.status").value("DOWN"))
                .andExpect(jsonPath("$.checks.database").value("DOWN"));
    }
}
