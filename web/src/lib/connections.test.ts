import { describe, expect, it } from "vitest";
import { buildConnectionPayload, CONNECTION_KINDS, kindSpec } from "./connections";

describe("buildConnectionPayload", () => {
  it("wraps token kinds as the raw token string", () => {
    const result = buildConnectionPayload("apify", { token: " apify_api_123 " });
    expect(result).toEqual({ ok: true, secret: "apify_api_123", metadata: {} });
  });

  it("builds JSON secrets for platform kinds", () => {
    const result = buildConnectionPayload("youtube", {
      refresh_token: "1//abc",
      client_id: "id",
      client_secret: "sec",
      channel_title: "My channel",
    });
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(JSON.parse(result.secret)).toEqual({
        refresh_token: "1//abc",
        client_id: "id",
        client_secret: "sec",
      });
      expect(result.metadata).toEqual({ channel_title: "My channel" });
    }
  });

  it("keeps JSON field order stable and JSON-safe", () => {
    const result = buildConnectionPayload("facebook", { access_token: 'EA"AB' });
    expect(result.ok).toBe(true);
    if (result.ok) expect(JSON.parse(result.secret)).toEqual({ access_token: 'EA"AB' });
  });

  it("rejects missing token fields", () => {
    expect(buildConnectionPayload("apify", {})).toMatchObject({ ok: false });
    expect(buildConnectionPayload("instagram", { access_token: "x", ig_user_id: "1" })).toMatchObject({
      ok: true,
    });
  });

  it("rejects unknown kinds", () => {
    expect(buildConnectionPayload("discord", {})).toMatchObject({ ok: false });
    expect(kindSpec("discord")).toBeUndefined();
  });

  it("covers every kind with a spec", () => {
    for (const spec of CONNECTION_KINDS) {
      expect(spec.title).toBeTruthy();
      expect(spec.secretFields.length).toBeGreaterThan(0);
    }
  });
});
