package sentinel;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimValidator;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtIssuerValidator;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.InvalidBearerTokenException;
import org.springframework.security.oauth2.server.resource.web.DefaultBearerTokenResolver;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;

import javax.crypto.spec.SecretKeySpec;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

@Configuration(proxyBeanMethods = false)
@EnableWebSecurity
class SecurityConfig {
    @Bean
    JwtDecoder walletDecoder(@Value("${WALLET_JWT_KEY}") String encodedKey) {
        var key = Base64.getDecoder().decode(encodedKey);
        if (key.length < 32) throw new IllegalArgumentException("WALLET_JWT_KEY needs at least 32 bytes");
        var decoder = NimbusJwtDecoder.withSecretKey(new SecretKeySpec(key, "HmacSHA256"))
                .macAlgorithm(MacAlgorithm.HS256).build();
        decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
                new JwtIssuerValidator("https://sandbox.sentinel.invalid"),
                new JwtTimestampValidator(Duration.ZERO),
                new JwtClaimValidator<Instant>("exp", Objects::nonNull),
                new JwtClaimValidator<List<String>>("aud", aud -> aud != null && aud.contains("sentinel-wallet"))));
        return decoder;
    }

    @Bean
    SecurityFilterChain walletSecurity(HttpSecurity http, Problems problems) throws Exception {
        var resolver = new DefaultBearerTokenResolver();
        AuthenticationEntryPoint unauthorized = (req, res, failure) ->
                problems.write(req, res, new Fault("AUTHENTICATION_REQUIRED"));
        return http
                .csrf(csrf -> csrf.disable())
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(auth -> auth.requestMatchers("/actuator/health", "/actuator/metrics").permitAll()
                        .anyRequest().authenticated())
                .exceptionHandling(errors -> errors.authenticationEntryPoint(unauthorized)
                        .accessDeniedHandler((req, res, failure) -> problems.write(req, res, new Fault("FORBIDDEN"))))
                .oauth2ResourceServer(oauth -> oauth.authenticationEntryPoint(unauthorized)
                        .bearerTokenResolver(request -> {
                            if (Collections.list(request.getHeaders("Authorization")).size() > 1) {
                                throw new InvalidBearerTokenException("Ambiguous credentials");
                            }
                            return resolver.resolve(request);
                        })
                        .jwt(jwt -> jwt.jwtAuthenticationConverter(token -> {
                            var actor = actor(token);
                            return UsernamePasswordAuthenticationToken.authenticated(actor, null, List.of());
                        })))
                .build();
    }

    static Actor actor(Jwt token) {
        return new Actor(id(token, "tenant_id"), id(token, "sub"), id(token, "sid"), token.getExpiresAt());
    }

    private static UUID id(Jwt jwt, String claim) {
        if (jwt.getClaims().get(claim) instanceof String value &&
                value.matches("[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")) {
            return UUID.fromString(value);
        }
        throw new InvalidBearerTokenException("Invalid wallet identity");
    }
}
