//go:build !js

// Command writers tests candidate DEFLATE streams on known gzip payloads.
// Set one block worker to make memory use and CPU comparisons predictable.
package main

import (
	"fmt"
	"io"
	"os"
	"strconv"

	"github.com/klauspost/compress/gzip"
	"github.com/klauspost/pgzip"
)

func run() error {
	if len(os.Args) != 4 {
		return fmt.Errorf("usage: writers gzip|pgzip level blocksize")
	}
	level, err := strconv.Atoi(os.Args[2])
	if err != nil {
		return err
	}
	block, err := strconv.Atoi(os.Args[3])
	if err != nil {
		return err
	}
	var w io.WriteCloser
	switch os.Args[1] {
	case "gzip":
		w, err = gzip.NewWriterLevel(os.Stdout, level)
	case "pgzip":
		z, e := pgzip.NewWriterLevel(os.Stdout, level)
		if e != nil {
			return e
		}
		if err = z.SetConcurrency(block, 1); err != nil {
			return err
		}
		w = z
	default:
		return fmt.Errorf("unknown writer")
	}
	if err != nil {
		return err
	}
	if _, err = io.Copy(w, os.Stdin); err != nil {
		return err
	}
	return w.Close()
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
