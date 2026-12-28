package io.github.russianranger.trasc;

import android.content.ContentProvider;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import java.io.FileNotFoundException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

/** In-memory document tree, no manifest registration and no external storage grants. */
final class InitialFolderTest extends ContentProvider {
    private static final String ROOT="1A2B-3C4D:Games/EQ";
    private final Path file;
    private long modified=1;
    private InitialFolderTest(Path input){file=input;}
    public boolean onCreate(){return true;}
    public String getType(Uri uri){return "application/octet-stream";}
    public Uri insert(Uri u,ContentValues v){throw new AssertionError("Provider insert");}
    public int delete(Uri u,String s,String[] a){throw new AssertionError("Provider delete");}
    public int update(Uri u,ContentValues v,String s,String[] a){throw new AssertionError("Provider update");}
    public Cursor query(Uri uri,String[] columns,String where,String[] args,String sort){
        String doc=DocumentsContract.getDocumentId(uri);
        MatrixCursor c=new MatrixCursor(columns);
        String dir=DocumentsContract.Document.MIME_TYPE_DIR;
        if(!"children".equals(uri.getLastPathSegment())){
            c.addRow(new Object[]{ROOT,"EQ",dir,null,1});
        }else if(ROOT.equals(doc)){
            c.addRow(new Object[]{ROOT+"/eqgame.exe","eqgame.exe",getType(uri),3,modified});
            c.addRow(new Object[]{ROOT+"/base.s3d","base.s3d",getType(uri),3,1});
            c.addRow(new Object[]{ROOT+"/maps","maps",dir,null,1});
        }else if(doc.equals(ROOT+"/maps")){
            c.addRow(new Object[]{doc+"/entry.txt","entry.txt",getType(uri),3,1});
        }else throw new AssertionError("Read outside the selected game");
        return c;
    }
    public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!"r".equals(mode)||!DocumentsContract.getDocumentId(uri).startsWith(ROOT+"/"))
            throw new AssertionError("Unexpected source access");
        return ParcelFileDescriptor.open(file.toFile(),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    static void verify(Context context)throws Exception{
        if(android.os.Build.VERSION.SDK_INT<29)return;
        Path dir=Files.createTempDirectory(context.getCacheDir().toPath(),"sd-tree");
        try{
            byte[] data={1,2,3};
            Path original=Files.write(dir.resolve("source"),data);
            InitialFolderTest provider=new InitialFolderTest(original);
            ContentResolver resolver=ContentResolver.wrap(provider);
            Uri uri=DocumentsContract.buildTreeDocumentUri("test.trasc.documents",ROOT);
            InitialSource selection=new InitialSource(uri,"traditional",true);
            if(selection.select(resolver,"EQ").getInt("files")!=3)throw new AssertionError("Missed document");
            SafLonImport.Provider docs=new SafLonImport.Provider(resolver,uri,true,false);
            InitialClient plan=InitialClient.folder("traditional",docs,docs.root());
            plan.copy(dir.resolve("private"),docs::open,false,n->{});
            if(!Arrays.equals(Files.readAllBytes(dir.resolve("private/maps/entry.txt")),data)
                    ||!Arrays.equals(Files.readAllBytes(original),data))throw new AssertionError("Incorrect copy");
            provider.modified++;
            if(plan.stamp().equals(InitialClient.folder("traditional",docs,docs.root()).stamp()))
                throw new AssertionError("Missed changed file");
        }finally{SessionArchive.removeTree(dir.toFile());}
    }
}
