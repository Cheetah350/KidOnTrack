import org.kidontrack.app.VerifiedShellStore;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import java.util.HexFormat;

public class VerifiedShellStoreContracts {
    interface Checked{void run()throws Exception;}
    static void require(boolean value,String label){if(!value)throw new AssertionError(label);}
    static void reject(Checked work,String label)throws Exception{try{work.run();}catch(IOException expected){return;}throw new AssertionError(label);}
    public static void main(String[] args)throws Exception{
        Path root=Path.of(args[0]),a=Path.of(args[1]),b=Path.of(args[2]);
        byte[] key=HexFormat.of().parseHex(args[3]);String pin=args[4],aid=args[5],bid=args[6];
        VerifiedShellStore store=new VerifiedShellStore(root);
        String first=store.install(a,key,pin,aid);
        reject(()->store.load(key,pin,aid),"not selected");
        store.select(first,key,pin,aid);
        require(new String(store.load(key,pin,aid).readAsset("/"),StandardCharsets.US_ASCII).equals("alpha"),"initial load");
        require(new String(store.load(key,pin,aid).readWorker(),StandardCharsets.US_ASCII).equals("worker\n"),"worker bytes");
        reject(()->store.load(key,pin,bid),"unauthorized identity");
        reject(()->store.load(key,"0".repeat(64),aid),"wrong key");
        reject(()->store.load(key,pin,aid).readAsset("/static/app.js?v=b"),"not in inventory");
        String second=store.install(b,key,pin,bid);
        require(store.load(key,pin,aid).bundleId().equals(aid),"staging does not activate");
        Path metadata=b.resolve("manifest.kot");byte[] original=Files.readAllBytes(metadata);
        Files.writeString(metadata,"extra\n",StandardOpenOption.APPEND);
        reject(()->store.install(b,key,pin,bid),"trailing manifest entry");
        Files.write(metadata,original);
        Files.writeString(b.resolve("extra"),"extra");
        reject(()->store.install(b,key,pin,bid),"extra package file");
        Files.delete(b.resolve("extra"));
        Path asset;
        try(var files=Files.list(b.resolve("assets"))){asset=files.findFirst().orElseThrow();}
        byte[] contents=Files.readAllBytes(asset);Files.delete(asset);Files.createSymbolicLink(asset,a.resolve("worker.js"));
        reject(()->store.install(b,key,pin,bid),"symbolic link");
        Files.delete(asset);Files.write(asset,contents);
        Files.writeString(asset,"tampered");
        reject(()->store.install(b,key,pin,bid),"changed bytes");
        require(store.load(key,pin,aid).bundleId().equals(aid),"failed package leaves active");
        store.select(second,key,pin,bid);
        require(new VerifiedShellStore(root).load(key,pin,bid).bundleId().equals(bid),"persistent marker");
        reject(()->store.load(key,pin,aid),"no automatic rollback");
        store.select(first,key,pin,aid);
        require(store.load(key,pin,aid).bundleId().equals(aid),"explicit rollback");
        reject(()->store.select("../bad",key,pin,aid),"unsafe generation");
        VerifiedShellStore.LoadedShell selected=store.load(key,pin,aid);
        Path worker=root.resolve(first).resolve("worker.js");Files.writeString(worker,"modified");
        reject(selected::readWorker,"recheck before serving");
        reject(()->store.load(key,pin,aid),"corrupt selected store");
        require(Files.exists(root.resolve(second)),"other generation retained");
        System.out.println("Verified shell package/store: 19 contracts PASS");
    }
}
