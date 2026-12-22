/**
 * Reach the user's own server over HTTP.
 *
 * Plain HTTP is accepted only for private addresses (home network, VPN), because
 * the password and the notes would otherwise be readable on the way. The address
 * rules are shared with the desktop through `sync-spec/address.json`.
 */

import { isObj, type Json, type Obj } from "./json.ts";

const PROTOCOL = 1;
const DEFAULT_PORT = 8095;
export const MAX_CHANGES = 500;
/** The server accepts 5 MB; the rest leaves room for the envelope. */
const MAX_PART_BYTES = 4 * 1024 * 1024;
const TIMEOUT_MS = 30_000;

export type ErrorCode =
  | "address" | "unreachable" | "not_izlek" | "outdated_app" | "outdated_server"
  | "password" | "too_many" | "signed_out" | "server";

export class ServerError extends Error {
  readonly code: ErrorCode;

  constructor(code: ErrorCode) {
    super(code);
    this.code = code;
  }
}

export interface Change {
  key: string;
  value: Obj | null;
  /** The version the value was made on top of; 0 when there is none yet. */
  base_version: number;
}

export interface RemoteRecord {
  key: string;
  value: Obj | null;
  version: number;
}

export interface SyncRequest {
  libraryId: string | null;
  cursor: number;
  changes: Change[];
}

export interface SyncResponse {
  libraryId: string;
  cursor: number;
  /** Stored keys with their new versions; the rest were outdated. */
  accepted: Map<string, number>;
  records: RemoteRecord[];
  more: boolean;
}

export interface Transport {
  exchange(request: SyncRequest): Promise<SyncResponse>;
}

export interface Device {
  id: string;
  name: string;
  last_seen_at: string | null;
  current: boolean;
}

const ADDRESS = /^(?:(https?):\/\/)?(\[[0-9a-f:.]+\]|[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)(?::(\d{1,5}))?\/?$/;
const PRIVATE_SUFFIXES = [".local", ".lan", ".internal", ".home.arpa", ".ts.net"];

function ipv4(host: string): number[] | null {
  const parts = host.split(".");
  if (parts.length !== 4 || !parts.every((part) => /^(?:0|[1-9]\d{0,2})$/.test(part))) return null;
  const bytes = parts.map(Number);
  return bytes.every((byte) => byte <= 255) ? bytes : null;
}

/** The eight groups of an IPv6 address, or `null` when it is not one. */
function ipv6(host: string): number[] | null {
  const halves = host.split("::");
  if (halves.length > 2) return null;
  const groups = halves.map((half) => (half === "" ? [] : half.split(":")));
  if (!groups.flat().every((group) => /^[0-9a-f]{1,4}$/.test(group))) return null;
  const [head = [], tail = []] = groups;
  const missing = 8 - head.length - tail.length;
  if (halves.length === 1 ? missing !== 0 : missing < 1) return null;
  return [...head, ...Array<string>(missing).fill("0"), ...tail].map((group) => parseInt(group, 16));
}

function isPrivate(host: string): boolean {
  const four = ipv4(host);
  if (four) {
    const [a = 0, b = 0] = four;
    return (
      a === 10 || a === 127 || (a === 172 && b >= 16 && b < 32) || (a === 192 && b === 168) ||
      (a === 169 && b === 254) || (a === 100 && b >= 64 && b < 128)
    );
  }
  const six = host.startsWith("[") ? ipv6(host.slice(1, -1)) : null;
  if (six) {
    const first = six[0] ?? 0;
    const loopback = six.slice(0, 7).every((group) => group === 0) && six[7] === 1;
    return loopback || (first & 0xfe00) === 0xfc00 || (first & 0xffc0) === 0xfe80;
  }
  return !host.includes(".") || PRIVATE_SUFFIXES.some((suffix) => host.endsWith(suffix));
}

/** Return the origin, such as `https://izlek.ornek.com`. */
export function parseAddress(typed: string): string {
  const match = ADDRESS.exec(typed.trim().toLowerCase());
  const [, scheme, host = "", typedPort] = match ?? [];
  const port = Number(typedPort ?? 0);
  const numeric = /^(?:\[.*\]|[\d.]+)$/.test(host);
  const known = !numeric || ipv4(host) !== null || (host.startsWith("[") && ipv6(host.slice(1, -1)) !== null);
  if (!match || port > 65535 || host.includes("..") || !known) throw new ServerError("address");
  const local = isPrivate(host);
  if (scheme === "http" && !local) throw new ServerError("address");
  const protocol = scheme ?? (local ? "http" : "https");
  // Typed without a scheme, a home address means the port the server uses.
  const used = port || (!scheme && local ? DEFAULT_PORT : 0);
  const usual = protocol === "https" ? 443 : 80;
  return `${protocol}://${host}` + (used && used !== usual ? `:${used}` : "");
}

/** Length in UTF-8, without needing a text encoder on the phone. */
function bytes(text: string): number {
  let size = 0;
  for (const letter of text) {
    const code = letter.codePointAt(0) ?? 0;
    size += code < 0x80 ? 1 : code < 0x800 ? 2 : code < 0x10000 ? 3 : 4;
  }
  return size;
}

export class ServerClient implements Transport {
  readonly address: string;
  private readonly token: string | null;

  constructor(address: string, token: string | null = null) {
    this.address = parseAddress(address);
    this.token = token;
  }

  private async request(method: string, path: string, body?: Obj): Promise<Obj | null> {
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), TIMEOUT_MS);
    let status: number;
    let text: string;
    let protocol: string;
    try {
      const answer = await fetch(this.address + path, {
        method,
        signal: stop.signal,
        headers: {
          Accept: "application/json",
          ...(body ? { "Content-Type": "application/json" } : {}),
          ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
        },
        ...(body ? { body: JSON.stringify({ protocol: PROTOCOL, ...body }) } : {}),
      });
      status = answer.status;
      protocol = answer.headers.get("x-izlek-protocol") ?? "";
      text = status === 204 ? "" : await answer.text();
    } catch {
      throw new ServerError("unreachable");
    } finally {
      clearTimeout(timer);
    }
    if (status === 204) return null;
    let value: Json = null;
    try {
      value = JSON.parse(text) as Json;
    } catch {
      // Something that is not İzlek answered; the status decides below.
    }
    if (status >= 200 && status < 300 && isObj(value)) return value;
    const code = isObj(value) ? value["code"] : null;
    if (code === "password" || code === "too_many" || code === "signed_out") throw new ServerError(code);
    if (code === "protocol") throw this.outdated(protocol);
    throw new ServerError("server");
  }

  private outdated(server: Json | undefined): ServerError {
    return new ServerError(Number(server) > PROTOCOL ? "outdated_app" : "outdated_server");
  }

  /** Check the server, sign this device in and return its key. */
  async connect(password: string, name: string): Promise<string> {
    let info: Obj | null = null;
    try {
      info = await this.request("GET", "/api/v1/info");
    } catch (error) {
      if (error instanceof ServerError && error.code === "unreachable") throw error;
    }
    if (info?.["app"] !== "izlek-server") throw new ServerError("not_izlek");
    if (info["protocol"] !== PROTOCOL) throw this.outdated(info["protocol"]);
    const answer = await this.request("POST", "/api/v1/devices", { password, name });
    const token = answer?.["token"];
    if (typeof token !== "string") throw new ServerError("server");
    return token;
  }

  async devices(): Promise<Device[]> {
    const answer = await this.request("GET", "/api/v1/devices");
    return (answer?.["devices"] ?? []) as unknown as Device[];
  }

  async removeDevice(id: string): Promise<void> {
    await this.request("DELETE", `/api/v1/devices/${encodeURIComponent(id)}`);
  }

  async exchange(request: SyncRequest): Promise<SyncResponse> {
    const accepted = new Map<string, number>();
    const parts = split(request.changes);
    for (;;) {
      const part = parts.shift() ?? [];
      const answer = await this.request("POST", "/api/v1/sync", {
        library_id: request.libraryId, cursor: request.cursor, changes: part as unknown as Json,
      });
      const response = read(answer, accepted);
      if (response.libraryId !== request.libraryId || !parts.length) return response;
    }
  }
}

function split(changes: Change[]): Change[][] {
  const parts: Change[][] = [[]];
  let size = 0;
  for (const change of changes) {
    const length = bytes(JSON.stringify(change));
    if (parts[parts.length - 1]?.length && size + length > MAX_PART_BYTES) {
      parts.push([]);
      size = 0;
    }
    parts[parts.length - 1]?.push(change);
    size += length;
  }
  return parts;
}

function read(answer: Obj | null, accepted: Map<string, number>): SyncResponse {
  const broken = () => new ServerError("server");
  if (!answer || typeof answer["library_id"] !== "string" || !Number.isInteger(answer["cursor"])) throw broken();
  if (!isObj(answer["accepted"]) || !Array.isArray(answer["records"]) || typeof answer["more"] !== "boolean") {
    throw broken();
  }
  for (const [key, version] of Object.entries(answer["accepted"])) accepted.set(key, Number(version));
  const records = answer["records"].map((item) => {
    if (!isObj(item) || typeof item["key"] !== "string" || !Number.isInteger(item["version"])) throw broken();
    const value = item["value"] ?? null;
    if (value !== null && !isObj(value)) throw broken();
    return { key: item["key"], value, version: Number(item["version"]) };
  });
  return {
    libraryId: answer["library_id"], cursor: Number(answer["cursor"]), accepted, records, more: answer["more"],
  };
}
