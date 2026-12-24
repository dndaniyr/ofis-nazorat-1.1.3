package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

func main() {
	exe, _ := os.Executable()
	dir := filepath.Dir(exe)
	c := exec.Command(filepath.Join(dir, "python", "pythonw.exe"), "-s", "-E", filepath.Join(dir, "app", "main.py"))
	c.Dir = dir
	if err := c.Start(); err != nil {
		t, _ := syscall.UTF16PtrFromString("Dastur fayllari topilmadi. Dasturni qayta o'rnating.\n" + err.Error())
		h, _ := syscall.UTF16PtrFromString("Ofis Nazorat")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(h)), 16)
	}
}
