//go:build js && wasm

// Same arguments and one block worker as the native historical writers.
package main

import (
	"bytes"
	"io"
	"syscall/js"

	"github.com/klauspost/compress/gzip"
	"github.com/klauspost/pgzip"
)

// Set by the builder matching the dependency versions in each module file.
var export string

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
	var w io.WriteCloser
	switch export {
	case "gzipParallel":
		z := pgzip.NewWriter(&dst)
		if z.SetConcurrency(1<<20, 1) != nil {
			return js.Null()
		}
		w = z
	case "gzipK20":
		w = gzip.NewWriter(&dst)
	default:
		return js.Null()
	}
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
	js.Global().Set(export, js.FuncOf(compress))
	select {}
}
