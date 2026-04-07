import { test, expect } from "@playwright/test";

test.describe("Visual Regression", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem("verdis-session-token", "test-token");
    });
  });

  test("dashboard light mode", async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem("verdis-theme-preference", "light");
    });
    await page.goto("/");
    await page.waitForTimeout(500); // Wait for theme to apply
    await expect(page).toHaveScreenshot("dashboard-light.png", {
      fullPage: true,
    });
  });

  test("dashboard dark mode", async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem("verdis-theme-preference", "dark");
    });
    await page.goto("/");
    await page.waitForTimeout(500);
    await expect(page).toHaveScreenshot("dashboard-dark.png", {
      fullPage: true,
    });
  });

  test("command palette appearance", async ({ page }) => {
    await page.goto("/");
    await page.keyboard.press("Meta+k");
    await page.waitForTimeout(300);
    await expect(page).toHaveScreenshot("command-palette.png");
  });

  test("keyboard help overlay", async ({ page }) => {
    await page.goto("/");
    await page.keyboard.press("Shift+/");
    await page.waitForTimeout(300);
    await expect(page).toHaveScreenshot("keyboard-help.png");
  });
});
