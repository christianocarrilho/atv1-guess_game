"""Verifica o fluxo do jogo pela interface HTTP publicada pelo NGINX."""

import argparse
import json
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8080")
    base_url = parser.parse_args().url.rstrip("/")

    with urlopen(f"{base_url}/", timeout=5) as response:
        home = response.read()
        assert response.status == 200 and b"<div id=\"root\">" in home, (
            "A página inicial do React não foi servida."
        )

    for route in ("/maker", "/breaker"):
        with urlopen(f"{base_url}{route}", timeout=5) as response:
            assert response.read() == home, f"Fallback do React inválido em {route}."

    with urlopen(f"{base_url}/api/health", timeout=5) as response:
        assert json.load(response) == {"status": "ok"}, "Health check do Flask inválido."

    def post(path, payload):
        request = Request(
            f"{base_url}/api{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    game_id = post("/create", {"password": "docker"}).get("game_id")
    assert isinstance(game_id, str) and game_id, "O jogo não retornou um ID válido."

    incorrect = post(f"/guess/{game_id}", {"guess": "compose"}).get("result")
    assert isinstance(incorrect, str) and incorrect.startswith("Incorrect"), (
        f"Resultado inesperado para a tentativa errada: {incorrect!r}"
    )

    correct = post(f"/guess/{game_id}", {"guess": "docker"}).get("result")
    assert correct == "Correct", f"Resultado inesperado para a tentativa certa: {correct!r}"

    print("Frontend, proxy, saúde do Flask e fluxo do jogo verificados.")


if __name__ == "__main__":
    main()
