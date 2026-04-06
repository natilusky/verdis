// Go fixture with common issues
// This file demonstrates typical Go code smells

package main

import (
    "io"
    "os"
)

// GO-ISSUE-001: Unchecked error (most common Go mistake)
func readFile(filename string) {
    data, err := os.ReadFile(filename)  // Error ignored
    process(data)
}

// GO-ISSUE-002: Multiple unchecked errors in sequence
func copyFile(src, dst string) {
    source, _ := os.Open(src)      // Error ignored with blank identifier
    defer source.Close()
    dest, _ := os.Create(dst)      // Error ignored
    defer dest.Close()
    io.Copy(dest, source)          // Error ignored
}

// GO-ISSUE-003: Defer in loop (defers execute in reverse order at func end)
func processFiles(filenames []string) {
    for _, filename := range filenames {
        f, _ := os.Open(filename)
        defer f.Close()            // All defers queue up; opened files leak
    }
}

// GO-ISSUE-004: Race condition with shared state
var counter int

func incrementCounter() {
    counter++                      // Not protected by mutex
}

// GO-ISSUE-005: Resource leak with goroutines
func startWorkers(count int) {
    for i := 0; i < count; i++ {
        go func() {
            // goroutine never exits, leaks resources
            for {
                // infinite loop
            }
        }()
    }
}

// GO-ISSUE-006: Type assertion without checking
func getValue(m map[string]interface{}, key string) int {
    return m[key].(int)           // Panics if key missing or wrong type
}

// GO-ISSUE-007: Nil pointer dereference risk
func getUserName(user *User) string {
    return user.Name              // Crashes if user is nil
}

type User struct {
    Name string
}

func process(data []byte) {
    // Process function placeholder
}
