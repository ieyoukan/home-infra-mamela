// Command home-review inspects offline Mamela output for this repository.
// It neither loads provider credentials nor executes plans.
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
)

const usage = `usage (from the repository root):
  home-review permissions STACK [--resource 'KIND NAME']
  home-review baseline STACK --db FILE --site FILE
  scripts/check.sh [--same-as COMMIT]`

var stacks = []string{"nginx", "k3s", "guests"}

func run(args []string, out io.Writer) error {
	if len(args) == 1 && args[0] == "stacks" {
		_, err := fmt.Fprintln(out, strings.Join(stacks, " "))
		return err
	}
	if len(args) < 2 {
		return errors.New(usage)
	}
	cmd, stack := args[0], args[1]
	if cmd == "graphs" && len(args) == 2 {
		return checkGraphs(stack, out)
	}
	if !slices.Contains(stacks, stack) {
		return errors.New(usage)
	}
	flags := flag.NewFlagSet(cmd, flag.ContinueOnError)
	dir := filepath.Join("prod", stack)
	switch cmd {
	case "permissions":
		filter := flags.String("resource", "", "full resource ID")
		if flags.Parse(args[2:]) != nil || flags.NArg() != 0 {
			return errors.New(usage)
		}
		raw, err := mamela("check", dir)
		if err != nil {
			return err
		}
		return permissions(out, raw, *filter)
	case "baseline":
		db := flags.String("db", "", "saved control-plane database")
		site := flags.String("site", "", "operator site file")
		if flags.Parse(args[2:]) != nil || flags.NArg() != 0 || *site == "" || *db == "" {
			return errors.New(usage)
		}
		raw, err := mamela("eval", dir)
		if err != nil {
			return err
		}
		return baseline(out, stack, raw, *db, *site)
	}
	return errors.New(usage)
}

func mamela(command, dir string) ([]byte, error) {
	c := exec.Command("mamela", command, "--json", dir)
	c.Stderr = os.Stderr
	raw, err := c.Output()
	if err != nil {
		return nil, fmt.Errorf("mamela %s %s: %w", command, dir, err)
	}
	return raw, nil
}

func main() {
	if err := run(os.Args[1:], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "home-review:", err)
		os.Exit(1)
	}
}
