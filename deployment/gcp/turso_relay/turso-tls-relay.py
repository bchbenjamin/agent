#!/usr/bin/env python3
"""Narrow TLS passthrough from GCP to the existing Turso database.

Only the configured GCP Tailscale peer may connect. TLS is not terminated here;
the client verifies the original Turso hostname end-to-end.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket

LISTEN_HOST = "100.73.46.31"
LISTEN_PORT = 18443
ALLOWED_PEER = ipaddress.ip_address("100.86.220.83")
UPSTREAM_HOST = "aiida-bchbenjamin.aws-ap-south-1.turso.io"
UPSTREAM_PORT = 443
MAX_CONNECTIONS = 8
IDLE_TIMEOUT = 900

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("turso-tls-relay")
semaphore = asyncio.Semaphore(MAX_CONNECTIONS)


def peer_allowed(peer: str) -> bool:
    try:
        return ipaddress.ip_address(peer) == ALLOWED_PEER
    except ValueError:
        return False


def public_addresses(hostname: str = UPSTREAM_HOST) -> tuple[str, ...]:
    if hostname != UPSTREAM_HOST:
        raise ValueError("upstream hostname is fixed")
    results = socket.getaddrinfo(hostname, UPSTREAM_PORT, type=socket.SOCK_STREAM)
    addresses = tuple(dict.fromkeys(item[4][0] for item in results))
    if not addresses:
        raise OSError("upstream DNS returned no addresses")
    for value in addresses:
        address = ipaddress.ip_address(value)
        if not address.is_global:
            raise ValueError("upstream DNS returned a non-public address")
    return addresses


async def copy_stream(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while True:
        data = await asyncio.wait_for(reader.read(65536), timeout=IDLE_TIMEOUT)
        if not data:
            return
        writer.write(data)
        await writer.drain()


async def relay(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    peer_info = writer.get_extra_info("peername")
    peer = str(peer_info[0]) if peer_info else "unknown"
    if not peer_allowed(peer):
        log.warning("reject peer=%s", peer)
        writer.close()
        await writer.wait_closed()
        return
    if semaphore.locked():
        log.warning("reject peer=%s reason=capacity", peer)
        writer.close()
        await writer.wait_closed()
        return

    async with semaphore:
        upstream_writer = None
        try:
            addresses = public_addresses()
            last_error: OSError | None = None
            for address in addresses:
                try:
                    upstream_reader, upstream_writer = await asyncio.wait_for(
                        asyncio.open_connection(address, UPSTREAM_PORT), timeout=8
                    )
                    break
                except OSError as exc:
                    last_error = exc
            else:
                raise last_error or OSError("unable to connect to fixed upstream")

            log.info("connected peer=%s upstream=%s", peer, UPSTREAM_HOST)
            tasks = {
                asyncio.create_task(copy_stream(reader, upstream_writer)),
                asyncio.create_task(copy_stream(upstream_reader, writer)),
            }
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()
        except (OSError, asyncio.TimeoutError, ValueError) as exc:
            log.info("closed peer=%s reason=%s", peer, type(exc).__name__)
        except asyncio.CancelledError:
            raise
        finally:
            if upstream_writer is not None:
                upstream_writer.close()
                await upstream_writer.wait_closed()
            writer.close()
            await writer.wait_closed()


async def main() -> None:
    retry = 1
    while True:
        try:
            server = await asyncio.start_server(relay, LISTEN_HOST, LISTEN_PORT, limit=65536)
            log.info("listening on Tailscale address %s:%d", LISTEN_HOST, LISTEN_PORT)
            async with server:
                await server.serve_forever()
        except OSError as exc:
            # Tailscale may assign its address after lingering user services start.
            log.info("Tailscale listener unavailable; retrying (%s)", type(exc).__name__)
            await asyncio.sleep(retry)
            retry = min(retry * 2, 30)


if __name__ == "__main__":
    asyncio.run(main())
