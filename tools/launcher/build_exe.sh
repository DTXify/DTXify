#!/bin/bash
# Cross-compile the Windows GUI launcher (DTXify.exe) from Linux with mingw-w64.
# Run from this folder (tools/launcher). Output: ../../DTXify.exe  (needs ../../DTXify.ico, made by make_icons.py)
set -e
cd "$(dirname "$0")"
APP_NAME="DTXify"; APP_ID="DTXify"
sub() { sed -e "s/{{APP_NAME}}/$APP_NAME/g" -e "s/{{APP_ID}}/$APP_ID/g" "$1" > "$2"; }
sub launcher.c.in launcher.c
sub launcher.rc.in launcher.rc
cp ../../"$APP_ID".ico .
x86_64-w64-mingw32-windres -I . launcher.rc -O coff -o launcher_res.o
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Wall launcher.c launcher_res.o -o ../../"$APP_ID".exe -lshell32 -lole32 -static
x86_64-w64-mingw32-strip ../../"$APP_ID".exe
rm -f launcher.c launcher.rc launcher_res.o "$APP_ID".ico
ls -l ../../"$APP_ID".exe
