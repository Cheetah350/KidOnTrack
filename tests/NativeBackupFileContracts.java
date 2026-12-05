package org.kidontrack.app;

import java.io.*;
import java.nio.file.*;
import java.security.DigestInputStream;
import java.security.DigestOutputStream;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.function.BooleanSupplier;

public final class NativeBackupFileContracts {
    interface Checked { void run() throws Exception; }
    static int checks;
    static void check(boolean yes) { if(!yes)throw new AssertionError();checks++; }
    static void reject(Checked run) throws Exception { try{run.run();throw new AssertionError("accepted invalid backup");}catch(IOException expected){checks++;} }
    public static void main(String[] args) throws Exception {
        Path source=Path.of(args[0]);long size=Files.size(source),space=size+NativeBackupFile.RESERVE;
        String length=Long.toString(size),mime="application/octet-stream";
        check(size>64L*1024*1024);
        check(NativeBackupFile.length(200,mime,length,null,false,space)==size);
        check(NativeBackupFile.length(200,mime,length,"identity",false,space)==size);
        reject(()->NativeBackupFile.length(206,mime,length,null,false,space));
        reject(()->NativeBackupFile.length(200,"text/html",length,null,false,space));
        reject(()->NativeBackupFile.length(200,mime,length,"gzip",false,space));
        reject(()->NativeBackupFile.length(200,mime,length,null,true,space));
        reject(()->NativeBackupFile.length(200,mime,length,null,false,space-1));
        for(String bad:new String[]{null,"0","511","513","+512"," 512","0512","9999999999999999999"})
            reject(()->NativeBackupFile.length(200,mime,bad,null,false,Long.MAX_VALUE));
        byte[] header;try(InputStream in=Files.newInputStream(source)){header=in.readNBytes(100);}
        NativeBackupFile.validateHeader(header,size);checks++;
        byte[] bad=header.clone();bad[0]=0;reject(()->NativeBackupFile.validateHeader(bad,size));
        bad[0]=header[0];bad[16]=0;bad[17]=3;reject(()->NativeBackupFile.validateHeader(bad,size));
        reject(()->NativeBackupFile.validateHeader(header,size-512));
        MessageDigest inHash=MessageDigest.getInstance("SHA-256"),outHash=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new DigestInputStream(Files.newInputStream(source),inHash);
            OutputStream out=new DigestOutputStream(OutputStream.nullOutputStream(),outHash)){
            NativeBackupFile.copy(in,out,size,()->true);
        }
        check(Arrays.equals(inHash.digest(),outHash.digest()));
        try(InputStream in=Files.newInputStream(source)){reject(()->NativeBackupFile.copy(in,OutputStream.nullOutputStream(),size,()->false));}
        byte[] shortInput=Arrays.copyOf(header,80);
        reject(()->NativeBackupFile.copy(new ByteArrayInputStream(shortInput),OutputStream.nullOutputStream(),size,()->true));
        reject(()->NativeBackupFile.copy(new ByteArrayInputStream(header),OutputStream.nullOutputStream(),size,()->true));
        try(InputStream in=Files.newInputStream(source)){int[] count={0};reject(()->NativeBackupFile.copy(in,OutputStream.nullOutputStream(),size,()->++count[0]<10));}
        System.out.println("Native backup file admission/streaming: "+checks+" contracts PASS (JVM, real SQLite)");
    }
}
