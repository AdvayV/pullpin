// Download one page, trusting only the certificates in a file: download FILE URL
package main

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

func main() {
	trusted, err := os.ReadFile(os.Args[1])
	stopIf(err)
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(trusted)
	client := http.Client{Timeout: 10 * time.Second, Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: pool}}}
	answer, err := client.Get(os.Args[2])
	stopIf(err)
	defer answer.Body.Close()
	_, err = io.Copy(os.Stdout, answer.Body)
	stopIf(err)
}

func stopIf(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
