// Compile once per Go release. Each exposes its own DEFLATE writer.
//go:build js && wasm

package main

import (
	"bytes"
	"compress/gzip"
	"io"
	"runtime"
	"syscall/js"
)

func compress(_ js.Value, args []js.Value) any {
	if len(args) != 1 {
		return js.Null()
	}
	n := args[0].Get("byteLength").Int()
	if n < 0 || n > 48<<20 {
		return js.Null()
	}
	b := make([]byte, n)
	if js.CopyBytesToGo(b, args[0]) != n {
		return js.Null()
	}
	var dst bytes.Buffer
	level := gzip.DefaultCompression
	if runtime.Version() == "go1.27.5" {
		level = 5
	}
	w, err := gzip.NewWriterLevel(&dst, level)
	if err != nil {
		return js.Null()
	}
	// Match the stdin copy in tools/regzip.go, including buffer boundaries.
	type reader struct{ io.Reader }
	if _, err := io.Copy(w, reader{bytes.NewReader(b)}); err != nil {
		return js.Null()
	}
	if err := w.Close(); err != nil {
		return js.Null()
	}
	data := dst.Bytes()
	out := js.Global().Get("Uint8Array").New(len(data))
	if js.CopyBytesToJS(out, data) != len(data) {
		return js.Null()
	}
	return out
}

func main() {
	name := "gzip126"
	if runtime.Version() == "go1.27.5" {
		name = "gzip127"
	}
	js.Global().Set(name, js.FuncOf(compress))
	select {}
}
