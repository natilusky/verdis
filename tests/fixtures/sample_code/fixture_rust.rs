// Rust fixture with common issues
// This file demonstrates typical Rust code smells

// RS-ISSUE-001: Excessive use of unwrap() (panics on error)
fn read_config(path: &str) -> String {
    std::fs::read_to_string(path).unwrap()
}

// RS-ISSUE-002: Unwrap in chain (no error context)
fn parse_port(s: &str) -> u16 {
    s.parse::<u16>().unwrap()
}

// RS-ISSUE-003: Unnecessary clone (performance issue)
fn process_string(s: String) -> String {
    let copied = s.clone();      // Clones without need
    copied.to_uppercase()
}

// RS-ISSUE-004: Missing error propagation (swallows errors)
fn fetch_data(url: &str) -> Option<String> {
    match std::fs::read_to_string(url) {
        Ok(data) => Some(data),
        Err(_) => None,          // Error context lost
    }
}

// RS-ISSUE-005: Inefficient string operations
fn build_message(parts: Vec<&str>) -> String {
    let mut msg = String::new();
    for part in parts {
        msg.push_str(part);      // Repeated allocations
        msg.push_str(", ");
    }
    msg
}

// RS-ISSUE-006: Clone instead of reference
struct Config {
    database_url: String,
}

fn process_config(config: Config) {
    let url = config.database_url.clone();  // Should use &str reference
    println!("{}", url);
}

// RS-ISSUE-007: Panic in library code
fn divide(a: i32, b: i32) -> i32 {
    if b == 0 {
        panic!("Division by zero");  // Should return Result instead
    }
    a / b
}

// RS-ISSUE-008: Unused Result (ignoring errors)
fn save_file(path: &str, content: &str) {
    std::fs::write(path, content);  // Error ignored
}

// RS-ISSUE-009: Inefficient Box usage
fn create_value() -> Box<i32> {
    Box::new(42)                // Unnecessary heap allocation
}
