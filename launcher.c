#define UNICODE
#define _UNICODE
#include <windows.h>
int WINAPI wWinMain(HINSTANCE a,HINSTANCE b,LPWSTR cmd,int flag){
 WCHAR root[32768],py[32768],params[256]=L"pythonw.exe -B app.py";
 DWORD n=GetModuleFileNameW(NULL,root,32768);
 if(n==0||n>32500) return 2;
 while(n>0&&root[n-1]!=L'\\')n--;
 root[n]=0;
 lstrcpyW(py,root);lstrcatW(py,L"runtime\\pythonw.exe");
 STARTUPINFOW si={0};si.cb=sizeof(si);PROCESS_INFORMATION pi={0};
 if(!CreateProcessW(py,params,NULL,NULL,FALSE,0,NULL,root,&si,&pi)){
   MessageBoxW(NULL,L"Please extract the entire ManJiang ZIP before launching.",L"InkLeaf",MB_ICONERROR);return 1;
 }
 CloseHandle(pi.hThread);CloseHandle(pi.hProcess);return 0;
}
