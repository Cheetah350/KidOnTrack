package org.kidontrack.app;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.*;
import java.util.stream.Stream;

/** Staging primitive for an app-private directory; never a WebView origin or a source of trust pins. */
public final class VerifiedShellStore {
    private static final int LIMIT=8*1024*1024, META_LIMIT=512*1024;
    private static final String HEADER="KOT-SHELL-PACKAGE-1", FORMAT="kidontrack-web-shell-ed25519-v1";
    private final Path root;
    public VerifiedShellStore(Path privateDirectory) throws IOException {
        if (!Files.isDirectory(privateDirectory,LinkOption.NOFOLLOW_LINKS)) throw new IOException("Private directory required");
        root=privateDirectory.toRealPath();
    }
    private static IOException invalid(){return new IOException("Shell package rejected");}
    // root is canonicalized at construction. Do not follow a replacement
    // symlink, including one in a previously canonical ancestor.
    private static void requireRoot(Path root)throws IOException{
        if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)||!root.equals(root.toRealPath()))throw invalid();
    }
    private static String hash(byte[] bytes) throws IOException {
        try {
            byte[] digest=MessageDigest.getInstance("SHA-256").digest(bytes);
            StringBuilder result=new StringBuilder(64);
            for(byte b:digest)result.append(Character.forDigit((b&255)>>>4,16)).append(Character.forDigit(b&15,16));
            return result.toString();
        } catch(GeneralSecurityException e){throw invalid();}
    }
    private static boolean hex64(String s){return s!=null&&s.matches("[a-f0-9]{64}");}
    private static String assetName(String url)throws IOException{return hash(url.getBytes(StandardCharsets.US_ASCII));}
    private static InputStream open(Path path)throws IOException{
        if(!Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS))throw invalid();
        return Files.newInputStream(path,LinkOption.NOFOLLOW_LINKS);
    }
    private static byte[] read(Path path,int max)throws IOException{
        try(InputStream input=open(path);ByteArrayOutputStream output=new ByteArrayOutputStream()){
            byte[] buffer=new byte[8192];int total=0;
            for(int n;(n=input.read(buffer))!=-1;){
                if(n<=0||n>max-total)throw invalid();
                output.write(buffer,0,n);total+=n;
            }
            return output.toByteArray();
        }
    }
    private static void writeNew(Path path,byte[] data)throws IOException{
        try(FileChannel channel=FileChannel.open(path,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){
            ByteBuffer buffer=ByteBuffer.wrap(data);while(buffer.hasRemaining())channel.write(buffer);channel.force(true);
        }
    }
    private static void entries(Path path,Set<String> expected)throws IOException{
        if(!Files.isDirectory(path,LinkOption.NOFOLLOW_LINKS))throw invalid();
        Set<String> remaining=new HashSet<>(expected);
        try(DirectoryStream<Path> stream=Files.newDirectoryStream(path)){
            for(Path child:stream)if(!remaining.remove(child.getFileName().toString()))throw invalid();
        }
        if(!remaining.isEmpty())throw invalid();
    }
    private static Set<String> names(String... values){return new HashSet<>(Arrays.asList(values));}
    private static final class Package {
        final Path directory;final byte[] metadata;
        final String bundle,key,signature,worker;
        final List<ShellVerifier.Asset> assets;
        Package(Path directory)throws IOException{
            this.directory=directory;
            entries(directory,names("manifest.kot","worker.js","assets"));
            metadata=read(directory.resolve("manifest.kot"),META_LIMIT);
            for(byte b:metadata)if(b!=10&&(b<32||b>126))throw invalid();
            String[] lines=new String(metadata,StandardCharsets.US_ASCII).split("\n",-1);
            if(lines.length<8||!HEADER.equals(lines[0])||!lines[lines.length-1].isEmpty()||
                !hex64(lines[1])||!hex64(lines[2])||lines[3].length()!=88||!hex64(lines[4])||
                !lines[5].matches("[1-9][0-9]{0,2}"))throw invalid();
            int count=Integer.parseInt(lines[5]);
            if(count>256||lines.length!=count+7)throw invalid();
            bundle=lines[1];key=lines[2];signature=lines[3];worker=lines[4];
            ArrayList<ShellVerifier.Asset> list=new ArrayList<>();Set<String> expected=new HashSet<>();long total=0;
            for(int i=6;i<6+count;i++){
                String[] fields=lines[i].split(" ",-1);
                if(fields.length!=3||!fields[0].matches("0|[1-9][0-9]{0,7}")||!hex64(fields[1])||
                    fields[2].length()>1024||!fields[2].matches("/[A-Za-z0-9_./?=&-]*"))throw invalid();
                long size=Long.parseLong(fields[0]);if(size>LIMIT-total||!expected.add(assetName(fields[2])))throw invalid();
                total+=size;list.add(new ShellVerifier.Asset(fields[2],size,fields[1]));
            }
            entries(directory.resolve("assets"),expected);
            assets=Collections.unmodifiableList(list);
        }
        Path asset(String url)throws IOException{
            if(!Files.isDirectory(directory,LinkOption.NOFOLLOW_LINKS)||
                !Files.isDirectory(directory.resolve("assets"),LinkOption.NOFOLLOW_LINKS))throw invalid();
            return directory.resolve("assets").resolve(assetName(url));
        }
        Path workerPath()throws IOException{
            if(!Files.isDirectory(directory,LinkOption.NOFOLLOW_LINKS))throw invalid();
            return directory.resolve("worker.js");
        }
        void verify(byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
            if(!ShellVerifier.verify(assets,worker,FORMAT,bundle,key,signature,rawKey,expectedKey,expectedBundle,
                url->open(url.equals("/sw.js")?workerPath():asset(url))))throw invalid();
        }
    }
    public static final class LoadedShell {
        private final Package pack;
        private final Path root;
        private LoadedShell(Package pack,Path root){this.pack=pack;this.root=root;}
        public String bundleId(){return pack.bundle;}
        /** Return exactly the verified bytes, not a path that may subsequently change. */
        public byte[] readAsset(String url)throws IOException{
            requireRoot(root);
            for(ShellVerifier.Asset asset:pack.assets)if(asset.url.equals(url)){
                byte[] data=read(pack.asset(url),(int)asset.bytes);
                if(data.length!=asset.bytes||!hash(data).equals(asset.sha256))throw invalid();
                return data;
            }
            throw invalid();
        }
        public byte[] readWorker()throws IOException{
            requireRoot(root);
            byte[] data=read(pack.workerPath(),LIMIT);
            if(!hash(data).equals(pack.worker))throw invalid();return data;
        }
    }
    private Path generation(String name,String expectedBundle)throws IOException{
        if(!hex64(expectedBundle)||name==null||
            !name.matches("[a-f0-9]{64}-[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")||
            !name.startsWith(expectedBundle+"-"))throw invalid();
        requireRoot(root);
        return root.resolve(name);
    }
    private static void cleanup(Path owned)throws IOException{
        if(owned==null||!Files.exists(owned,LinkOption.NOFOLLOW_LINKS))return;
        try(Stream<Path> paths=Files.walk(owned)){
            Iterator<Path> reversed=paths.sorted(Comparator.reverseOrder()).iterator();
            while(reversed.hasNext())Files.deleteIfExists(reversed.next());
        }
    }
    public synchronized String install(Path candidate,byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
        requireRoot(root);
        Package source=new Package(candidate);source.verify(rawKey,expectedKey,expectedBundle);
        Path stage=Files.createTempDirectory(root,".stage-");
        try{
            Files.createDirectory(stage.resolve("assets"));writeNew(stage.resolve("manifest.kot"),source.metadata);
            for(ShellVerifier.Asset a:source.assets)writeNew(stage.resolve("assets").resolve(assetName(a.url)),read(source.asset(a.url),(int)a.bytes));
            writeNew(stage.resolve("worker.js"),read(source.workerPath(),LIMIT));
            new Package(stage).verify(rawKey,expectedKey,expectedBundle);
            String name=expectedBundle+"-"+UUID.randomUUID();
            Files.move(stage,generation(name,expectedBundle),StandardCopyOption.ATOMIC_MOVE);
            return name;
        }finally{cleanup(stage);}
    }
    /** Caller explicitly chooses the independently authorized generation (including rollback). */
    public synchronized void select(String name,byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
        new Package(generation(name,expectedBundle)).verify(rawKey,expectedKey,expectedBundle);
        Path active=root.resolve("active");
        if(Files.exists(active,LinkOption.NOFOLLOW_LINKS)&&!Files.isRegularFile(active,LinkOption.NOFOLLOW_LINKS))throw invalid();
        Path marker=root.resolve(".active-"+UUID.randomUUID());
        try{
            writeNew(marker,(name+"\n").getBytes(StandardCharsets.US_ASCII));
            Files.move(marker,active,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
        }finally{Files.deleteIfExists(marker);}
    }
    public synchronized LoadedShell load(byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
        requireRoot(root);
        byte[] raw=read(root.resolve("active"),128);
        if(raw.length!=102||raw[101]!=10)throw invalid();
        for(byte b:raw)if(b<0)throw invalid();
        String marker=new String(raw,StandardCharsets.US_ASCII);
        return loadGeneration(marker.substring(0,101),rawKey,expectedKey,expectedBundle);
    }
    /** Inspect at most 64 entries and four exact-identity candidates.
     * Return a verified name, never activate it or infer a rollback identity. */
    public synchronized String findVerifiedGeneration(byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
        if(!hex64(expectedBundle))throw invalid();
        requireRoot(root);
        List<String> names=new ArrayList<>();int seen=0;
        try(DirectoryStream<Path> entries=Files.newDirectoryStream(root)){
            for(Path entry:entries){
                if(++seen>64)throw invalid();
                String name=entry.getFileName().toString();
                if(!name.startsWith(expectedBundle+"-"))continue;
                try{generation(name,expectedBundle);}catch(IOException rejected){continue;}
                names.add(name);if(names.size()>4)throw invalid();
            }
        }
        Collections.sort(names);
        for(String name:names){
            try{loadGeneration(name,rawKey,expectedKey,expectedBundle);return name;}
            catch(IOException rejected){/* try only the same authorized identity */}
        }
        throw invalid();
    }
    /** Verify an explicitly named generation without trusting or changing the active marker. */
    public synchronized LoadedShell loadGeneration(String name,byte[] rawKey,String expectedKey,String expectedBundle)throws IOException{
        Package pack=new Package(generation(name,expectedBundle));
        pack.verify(rawKey,expectedKey,expectedBundle);return new LoadedShell(pack,root);
    }
}
