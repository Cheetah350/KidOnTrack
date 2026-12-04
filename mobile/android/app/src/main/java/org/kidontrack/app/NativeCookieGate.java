package org.kidontrack.app;

/** A process-wide lease for an asynchronous browser cookie write.
 * Closing a renderer does not cancel the underlying CookieManager operation. */
final class NativeCookieGate {
    private static Lease active;
    static final class Lease implements AutoCloseable {
        private Lease(){}
        @Override public void close(){synchronized(NativeCookieGate.class){if(active==this)active=null;}}
    }
    static synchronized boolean busy(){return active!=null;}
    static synchronized Lease begin(){
        if(active!=null)throw new IllegalStateException("Cookie write pending");
        active=new Lease();return active;
    }
}
