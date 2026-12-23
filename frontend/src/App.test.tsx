import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "./lib/theme";
import { AuthProvider } from "./lib/auth";
import { LoginPage } from "./features/auth/LoginPage";
import { PRODUCTS, TAGLINE } from "./config/products";

describe("Vistaro Phase 1 Foundation", () => {
  it("defines all 7 products with motives and accent colors", () => {
    expect(PRODUCTS).toHaveLength(7);
    expect(TAGLINE).toContain("One connected business");
    for (const p of PRODUCTS) {
      expect(p.motive.length).toBeGreaterThan(5);
      expect(p.accentColor).toMatch(/^#[0-9A-Fa-f]{6}$/);
    }
  });

  it("renders login screen with accessible form controls", () => {
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <LoginPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    );
    expect(screen.getByRole("heading", { name: /log in to your workspace/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
  });
});
