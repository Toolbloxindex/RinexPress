// Command regzip recreates the standard Go gzip stream of stdin.
// Matching compression settings is a hypothesis, never an identity test.
package main

import (
	"compress/gzip"
	"fmt"
	"io"
	"os"
	"strconv"
)

func run() error {
	level := gzip.DefaultCompression
	var err error
	if len(os.Args) > 1 {
		level, err = strconv.Atoi(os.Args[1])
		if err != nil {
			return err
		}
	}
	zw, err := gzip.NewWriterLevel(os.Stdout, level)
	if err != nil {
		return err
	}
	if _, err = io.Copy(zw, os.Stdin); err != nil {
		return err
	}
	return zw.Close()
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
