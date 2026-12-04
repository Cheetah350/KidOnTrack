package org.kidontrack.app;

import java.net.URI;

/** Routing for a verified native shell. Network permission is not TLS trust. */
final class NativeShellRoute {
    enum Kind { SIGNED, NETWORK, DENY }
    final Kind kind;
    final String asset;
    private NativeShellRoute(Kind kind, String asset) { this.kind=kind;this.asset=asset; }
    private static NativeShellRoute signed(String asset) { return new NativeShellRoute(Kind.SIGNED,asset); }
    private static NativeShellRoute deny() { return new NativeShellRoute(Kind.DENY,null); }
    private static NativeShellRoute network() { return new NativeShellRoute(Kind.NETWORK,null); }

    static NativeShellRoute decide(String origin,String address,String method,boolean mainFrame) {
        try {
            URI uri=URI.create(address);
            if(!origin.equals(PrivateOrigin.from(uri)))return deny();
            String path=uri.getRawPath(),query=uri.getRawQuery();
            if(path==null||path.isEmpty())path="/";
            if("GET".equals(method)&&path.equals("/")&&query==null)return signed("/");
            if("GET".equals(method)&&path.equals("/calendar-oauth"))return signed("/static/calendar-oauth.html");
            if(mainFrame)return deny();
            if(path.startsWith("/api/")){
                String decoded=uri.getPath();
                if(decoded==null||decoded.contains("\\")||decoded.contains("//")||
                    path.toLowerCase(java.util.Locale.ROOT).matches(".*%(?:2f|5c).*")||
                    !uri.normalize().getRawPath().equals(path))return deny();
                for(String part:decoded.split("/",-1))if(part.equals(".")||part.equals(".."))return deny();
                return network();
            }
            if(!"GET".equals(method))return deny();
            String target=path+(query==null?"":"?"+query);
            if(target.length()>1024||!target.matches("/[A-Za-z0-9_./?=&-]*")||
                !uri.normalize().getRawPath().equals(path)||path.contains("//")||
                (query!=null&&(query.isEmpty()||query.contains("?"))))return deny();
            if(path.equals("/manifest.webmanifest")&&query==null)return signed(target);
            // Optional, online-only OCR distribution is not part of the signed
            // core. Never let a missing core asset fall through to the server.
            if(path.startsWith("/static/vendor/tesseract/"))return query==null?network():deny();
            if(path.startsWith("/static/")&&!path.endsWith("/"))return signed(target);
            return deny(); // includes service-worker registration and unknown paths
        } catch(IllegalArgumentException ex) { return deny(); }
    }
}
