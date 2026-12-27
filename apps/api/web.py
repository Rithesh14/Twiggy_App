"""Serve only the entry point and the exact hashed Vite assets in a built release."""

import re
from pathlib import Path

from fastapi import FastAPI, Request, Response

ASSET = re.compile(r"assets/index-[a-zA-Z0-9_-]{8,64}\.(?:css|js)")
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; font-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'; object-src 'none'"
)


def web_files(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Build the browser application before serving it")
    for file in root.rglob("*"):
        name = file.relative_to(root).as_posix()
        if (
            file.is_symlink()
            or file.is_junction()
            or not file.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Unexpected linked web asset")
        if file.is_dir() and name == "assets":
            continue
        if not file.is_file() or (name != "index.html" and not ASSET.fullmatch(name)):
            raise ValueError("Unexpected web output")
        files[name] = file.read_bytes()
    index = files.get("index.html", b"").decode()
    linked = set(re.findall(r'(?:src|href)="/([^"]+)"', index))
    if linked != files.keys() - {"index.html"} or {Path(k).suffix for k in linked} != {
        ".css",
        ".js",
    }:
        raise ValueError("Incomplete browser build")
    return files


def register_web(app: FastAPI) -> None:
    files = web_files(Path(__file__).resolve().parents[1] / "web" / "dist")

    @app.api_route("/", methods=["GET", "HEAD"])
    def index() -> Response:
        return Response(
            files["index.html"],
            media_type="text/html",
            headers={
                "Content-Security-Policy": CSP,
                "Permissions-Policy": "microphone=(self), camera=(), geolocation=(self)",
            },
        )

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"])
    def favicon() -> Response:
        return Response(status_code=204)

    @app.api_route("/assets/{filename}", methods=["GET", "HEAD"])
    def asset(filename: str, request: Request) -> Response:
        content = files.get("assets/" + filename)
        if content is None:
            return Response(status_code=404)
        request.state.immutable = True
        return Response(
            content, media_type="text/css" if filename.endswith(".css") else "text/javascript"
        )
