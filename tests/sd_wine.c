/* Disposable Windows file API exercise in the same PRoot asset view as Wine. */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#define REQUIRE(condition) do { if (!(condition)) {fprintf(stderr,"failed line %d, Win32 error %lu\n", __LINE__,GetLastError());return 1;} } while (0)
int main(void) {
    static const char *asset="Z:\\client\\ZONE 2411.S3D";
    HANDLE f=CreateFileA(asset,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    REQUIRE(f!=INVALID_HANDLE_VALUE);
    REQUIRE(GetFileSize(f,NULL)==13);
    char data[14]={0}; DWORD n;
    REQUIRE(ReadFile(f,data,13,&n,NULL)&&n==13&&!strcmp(data,"2411 contents"));
    HANDLE m=CreateFileMappingA(f,NULL,PAGE_READONLY,0,0,NULL);
    REQUIRE(m!=NULL);
    const char *mapped=MapViewOfFile(m,FILE_MAP_READ,0,0,0);
    REQUIRE(mapped&&!memcmp(data,mapped,13));
    UnmapViewOfFile(mapped);CloseHandle(m);CloseHandle(f);
    f=CreateFileA(asset,GENERIC_WRITE,0,NULL,OPEN_EXISTING,0,NULL);
    REQUIRE(f==INVALID_HANDLE_VALUE);
    f=CreateFileA("Z:\\client\\win-settings.ini",GENERIC_WRITE,0,NULL,CREATE_ALWAYS,0,NULL);
    REQUIRE(f!=INVALID_HANDLE_VALUE && WriteFile(f,"new",3,&n,NULL)&&n==3);
    CloseHandle(f);
    puts("PASS Windows case folding, asset reads and mapping, write refusal and private settings");
    return 0;
}
