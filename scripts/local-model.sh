#!/bin/bash
# Optional development server for Apple Silicon, tested with Python 3.12. Run separately from the Fixin web server.
# First run installs packages into a dedicated venv and downloads ~290 MB of model files.
set -euo pipefail
umask 077

base=${FIXIN_MODEL_HOME:-"$HOME/Library/Caches/Fixin/mlx"}
python=${FIXIN_MLX_PYTHON:-python3}
revision=a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3
url="https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit/resolve/$revision"
mkdir -p "$base/model"
base=$(cd "$base" && pwd -P)
venv="$base/venv"
model="$base/model"
if [[ ! -x "$venv/bin/python" ]]; then
    "$python" -m venv "$venv"
fi
if [[ ! -x "$venv/bin/mlx_lm.server" ]]; then
    "$venv/bin/python" -m pip install --only-binary=:all: 'mlx-lm==0.32.2' 'mlx==0.33.0' 'transformers==5.27.1'
fi

cd "$model"
for file in added_tokens.json config.json merges.txt model.safetensors model.safetensors.index.json \
    special_tokens_map.json tokenizer.json tokenizer_config.json vocab.json; do
    if [[ ! -s "$file" ]]; then
        curl -fLsS --retry 2 "$url/$file" -o "$file.part"
        mv "$file.part" "$file"
    fi
done
printf '%s  model.safetensors\n' 'ddffab9cbc7bf6dde941c6724841eeca8981fcfa81ca20ff8efff1396326d153' | shasum -a 256 -c -

export HF_HUB_OFFLINE=1
exec "$venv/bin/mlx_lm.server" --model "$model" --host 127.0.0.1 --port 8795 \
    --allowed-origins http://127.0.0.1:8795
