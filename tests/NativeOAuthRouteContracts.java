package org.kidontrack.app;

public class NativeOAuthRouteContracts {
    static final String ORIGIN = "https://family.home.arpa:8443";
    static final String QUERY = "?client_id=fixture&response_type=code&redirect_uri=https%3A%2F%2Ffamily.home.arpa%3A8443%2Fcalendar-oauth&scope=calendar+read&state=n_" + "a".repeat(43) + "&code_challenge=" + "b".repeat(43) + "&code_challenge_method=S256";
    public static void main(String[] args) {
        String google = "https://accounts.google.com/o/oauth2/v2/auth" + QUERY + "&prompt=consent&access_type=offline";
        String outlook = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize" + QUERY + "&prompt=select_account&response_mode=query";
        if (!NativeOAuthRoute.allows(ORIGIN, google) || !NativeOAuthRoute.allows(ORIGIN, outlook)) throw new AssertionError("valid");
        String[] invalid = {google.replace("https://", "http://"), google.replace("accounts.google.com/", "accounts.google.com.evil.invalid/"), google.replace("accounts.google.com/", "user@accounts.google.com/"), google.replace("accounts.google.com/", "accounts.google.com:443/"), google.replace("/o/oauth2/v2/auth", "/o/oauth2/v2/other"), google.replace("family.home.arpa", "other.home.arpa"), google + "&state=n_" + "a".repeat(43), google + "&unknown=x", google + "#fragment", google.replace("state=n_", "state="), google.replace("method=S256", "method=plain"), google.replace("scope=calendar+read", "scope=%0a"), outlook.replace("response_mode=query", "response_mode=form_post")};
        for (String value : invalid) if (NativeOAuthRoute.allows(ORIGIN, value)) throw new AssertionError(value);
        System.out.println("Native OAuth route: " + (2 + invalid.length) + " contracts PASS");
    }
}
