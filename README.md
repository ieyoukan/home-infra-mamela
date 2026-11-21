# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。非公開（宣言にサイトの値が入る）。

- `main` に push するだけで反映される（mamelacd が 1 分ごとに pull する。Actions は使わない）。先頭のコミットの作者が `authors` にいれば、plan して承認し、apply する（`sync = "push"`、Mamela の ADR 0014）。結果は commit status（`mamela/<dir>`）に出る。
- 管理するのは mochi の pool `mamela-lab` の中だけ。ほかのノードのゲストは Foreign で、読むだけ。
- 宣言（Pome のディレクトリ）: `lab/k3s`、`lab/web`。Pome の名前が stack になる。
- 宣言から消した物の削除は、push では承認されない。status に出る `mamela approve <digest>` を、Control Plane のホストで実行すると削除される（ADR 0013）。
- 既存の Terraform の管理（`home-infra`）は、ここには移していない。Mamela の境界の外にあるため。



## 編集する場所

`lab/k3s` と `lab/web` は、それぞれ独立した宣言（Pome / stack）のまま。ファイル分割によって、管理対象や設定値は変えていない。

| 編集したいもの | 場所 |
|---|---|
| 全体の組み立て | `lab/<stack>/src/main.emel` |
| Proxmox の site、ネットワークなどの設定値 | `lab/<stack>/src/config.emel` |
| k3s・mamelet・node_exporter の版と SHA256、Caddy の鍵の SHA256 | `lab/k3s/releases.json` |
| VM の名前、CPU、メモリ、ディスク、IP | `lab/<stack>/src/vms.emel` |
| 各 VM に何を入れるか | `lab/<stack>/src/software.emel` |
| node_exporter、検証用ユーザー、Caddy リポジトリの導入手順 | `lab/k3s/src/recipes/*.emel` |
| ArgoCD の HelmChart と values | `lab/k3s/manifests/argocd.yaml` |
| node_exporter の systemd unit | `lab/k3s/files/node-exporter.service` |

`software.emel` で配置先を決め、`recipes/` の公開関数で Graph に必要なリソースを加える。Caddy は現在もリポジトリと鍵だけを宣言し、パッケージは入れない。共通設定は各 Pome の `config.emel` に置き、VM 固有の値は `vms.emel` に置く。

## YAML / unit ファイルを変更するとき

宣言の WASM は実行時にファイルを読めないため、編集用ファイルから Emela の定数を生成する。Python 3.9 以上で、リポジトリのルートから実行する。

```sh
python3 scripts/generate-assets.py
python3 scripts/generate-assets.py --check
```

編集用の YAML / unit・`releases.json` と、生成された `lab/k3s/src/generated/*.emel` を一緒にコミットする。生成ファイルは直接編集しない。生成時は改行を LF にそろえ、末尾の改行を一つ除く（従来の Emela の複数行文字列と同じ内容にするため）。`#{...}` も変数展開せず、そのままの文字として埋め込む。

mamelacd はコミットされた生成ファイルを使う。push 時や Control Plane 上で生成スクリプトが自動実行されるわけではない。生成忘れをコミット時に検出するには、次を一度実行する。

```sh
git config core.hooksPath .githooks
```

pre-commit は作業ツリーではなく **ステージしたファイル** 同士を比較する。生成し直したら、YAML / unit と生成ファイルを再度 `git add` する。

Emela のモジュールを変更したときは、固定版のツールチェーンと依存を用意した環境で `emela fmt --check lab/k3s`、`emela check lab/k3s`（web なら `lab/web`）も実行する。`lab/k3s/Pome.toml` にある Control Plane 用の一時的な `[replace]` は、今回の分割では変更していない。

## バージョンを更新するとき

URL や展開先を手で直す必要はない。正本は `lab/k3s/releases.json` で、node_exporter の URL と展開先はバージョンから生成する。次のコマンドは、指定した版の公式 GitHub リリースから対象ファイルの SHA256 を取得し、pin と Emela 定数を更新する。`latest` は使わない。

```sh
python3 scripts/update-releases.py node-exporter 1.13.0
python3 scripts/update-releases.py k3s v1.37.2+k3s1
```

`--check` を付けると、今の pin がその公式リリースと一致するかだけを確かめ、ファイルを書き換えない。GitHub が配布ファイルの digest を返す場合はそれを使い、古いリリースでは公式のチェックサム一覧から対象ファイルを探す。未知の版・対象ファイルなし・読めない SHA256 は拒否する。インフラの操作はしない。

mamelet は Control Plane が配る自前のバイナリなので、その **Linux amd64 バイナリ** から計算する。

```sh
python3 scripts/update-releases.py mamelet 0.10.0 --binary /path/to/mamelet-linux-amd64
python3 scripts/update-releases.py caddy-key
```

mamelet のコマンドは、Control Plane へのバイナリ配備まで自動では行わない。配るファイルと宣言の SHA256 をそろえる。Caddy のコマンドは、現在設定している公式配布先の鍵の SHA256 を取り直す。変更した pin と生成ファイルをレビューしてコミットすると、通常の GitOps の流れで反映される。

補助スクリプトの検証: `python3 -m unittest discover -s scripts -p 'test_*.py'`。
