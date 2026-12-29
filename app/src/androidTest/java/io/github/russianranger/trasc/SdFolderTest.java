package io.github.russianranger.trasc;

import android.content.Context;
import android.os.Environment;
import android.provider.DocumentsContract;
import java.nio.file.*;
import java.util.Arrays;

/** Disposable Android 13 CI emulator. Never point this test at a user directory. */
final class SdFolderTest {
    static void check(boolean ok){if(!ok)throw new AssertionError("SD client fixture failed");}
    static void verify(Context context)throws Exception {
        check(SdStorage.enabled());
        Path documents=Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS).toPath();
        Files.createDirectories(documents);
        Path card=Files.createTempDirectory(documents,"TRASC-SD-test-");
        Path work=Files.createTempDirectory(context.getFilesDir().toPath(),"sd-test-");
        try{
            Path chosen=SdStorage.folder(context,DocumentsContract.buildTreeDocumentUri(
                "com.android.externalstorage.documents","primary:Documents/"+card.getFileName()));
            check(chosen.equals(card.toRealPath()));
            Path game=Files.createDirectories(work.resolve("client/current"));
            byte[] zone=new byte[1024*1024+9];zone[0]=45;
            Files.write(game.resolve("Big Zone.eqg"),zone);
            Files.write(game.resolve("eqgame.exe"),new byte[]{1,2,3});
            Files.write(game.resolve("eqclient.ini"),new byte[]{42});
            Files.write(game.resolve("trasc-client.json"),new byte[]{1});
            SdClient a=new SdClient(work,"custom",n->{});
            Path output=a.export(chosen);
            check(Arrays.equals(zone,Files.readAllBytes(output.resolve("Big Zone.eqg"))));
            a.migrate(output);
            SdClient b=new SdClient(work,"custom",n->{});
            check(b.read(game));
            check(b.validate(game,true,work.resolve("table")).count==1);
            check(Files.size(game.resolve("Big Zone.eqg"))<100);
            b.tested();b.release();
            b.internal();
            check(Arrays.equals(zone,Files.readAllBytes(game.resolve("Big Zone.eqg"))));
        }finally{SessionArchive.removeTree(card.toFile());SessionArchive.removeTree(work.toFile());}
    }
}
