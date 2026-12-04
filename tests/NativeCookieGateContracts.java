package org.kidontrack.app;

public class NativeCookieGateContracts {
    static void check(boolean value){if(!value)throw new AssertionError("cookie write gate");}
    public static void main(String[] args)throws Exception{
        check(!NativeCookieGate.busy());
        NativeCookieGate.Lease first=NativeCookieGate.begin();check(NativeCookieGate.busy());
        try{NativeCookieGate.begin();throw new AssertionError("parallel write");}catch(IllegalStateException expected){}
        // Renderer loss is not completion: no replacement write until callback.
        java.util.concurrent.atomic.AtomicBoolean observed=new java.util.concurrent.atomic.AtomicBoolean();
        Thread other=new Thread(()->observed.set(NativeCookieGate.busy()));other.start();other.join();check(observed.get());
        first.close();check(!NativeCookieGate.busy());
        NativeCookieGate.Lease second=NativeCookieGate.begin();
        first.close();check(NativeCookieGate.busy()); // duplicate stale callback
        second.close();check(!NativeCookieGate.busy());
        try(NativeCookieGate.Lease ignored=NativeCookieGate.begin()){check(NativeCookieGate.busy());throw new java.io.IOException("synthetic start failure");}
        catch(java.io.IOException expected){}
        check(!NativeCookieGate.busy());
        System.out.println("Native cookie-write lifecycle contracts: PASS");
    }
}
