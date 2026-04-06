// TypeScript fixture with common issues
// This file demonstrates typical TypeScript code smells

// TST-ISSUE-001: Overuse of 'any' type (loose typing)
function processData(data: any): any {
    return data.property;  // No type safety
}

// TST-ISSUE-002: Missing null/undefined checks
interface User {
    name: string;
    email?: string;
}

function getUserEmail(user: User): string {
    return user.email.toLowerCase();  // Could throw if email is undefined
}

// TST-ISSUE-003: Callback hell / Promise chaining issues
function fetchUserData(userId: number): Promise<void> {
    return fetchUser(userId).then((user) => {
        return fetchPosts(user.id).then((posts) => {
            return fetchComments(posts[0].id).then((comments) => {
                console.log(comments);
            });
        });
    });
}

// TST-ISSUE-004: Implicit 'any' return type
function calculateTotal(items: any[]) {
    let total = 0;
    for (const item of items) {
        total += item.price;  // No validation
    }
    return total;
}

// TST-ISSUE-005: Missing error handling in async functions
async function fetchConfig(): Promise<any> {
    const response = await fetch('/api/config');
    return response.json();  // No error handling if fetch fails
}

// TST-ISSUE-006: Loose equality checks
function compareValues(a: any, b: any): boolean {
    return a == b;  // Should use ===
}

// TST-ISSUE-007: Unused variables
function processItems(items: any[]): number {
    const itemCount = items.length;
    const unused = "this is never used";
    return itemCount;
}
