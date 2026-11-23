# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。非公開（宣言にサイトの値が入る）。

- `main` に push するだけで反映される（mamelacd が 1 分ごとに pull する。Actions は使わない）。先頭のコミットの作者が `authors` にいれば、plan して承認し、apply する（`sync = "push"`、Mamela の ADR 0014）。結果は commit status（`mamela/<dir>`）に出る。
- 管理するのは mochi の pool `mamela-lab` の中と、guard の設定で名指しした既存のゲスト（今は aduki の LXC 102、nginx）だけ。ほかのゲストは Foreign で、読むだけ。名指しの手順と記録は [docs/migration.md](docs/migration.md)。
- 宣言（Pome のディレクトリ）: `lab/k3s`、`lab/web`、`prod/nginx`（本番の 102。引き継いだもので、作り直さない）。Pome の名前が stack になる。
- 宣言から消した物の削除は、push では承認されない。status に出る `mamela approve <digest>` を、Control Plane のホストで実行すると削除される（ADR 0013）。
- 既存の Terraform の管理（`home-infra`）は、ここには移していない。Mamela の境界の外にあるため。



## 編集する場所

`lab/k3s`、`lab/web`、`prod/nginx` は、それぞれ独立した宣言（Pome / stack）。

| 編集したいもの | 場所 |
|---|---|
| 全体の組み立て | `lab/<stack>/src/main.emel` |
| Proxmox の site、ネットワーク、ソフトウェアの版 | `lab/<stack>/src/config.emel` |
| VM の名前、CPU、メモリ、ディスク、IP | `lab/<stack>/src/vms.emel` |
| 各 VM に何を入れるか | `lab/<stack>/src/software.emel` |
| node_exporter、検証用ユーザー、Caddy リポジトリの導入手順 | `lab/k3s/src/recipes/*.emel` |
| ArgoCD の HelmChart と values | `lab/k3s/manifests/argocd.yaml`（`K3s.manifest_from` が指す） |
| node_exporter の systemd unit | `lab/k3s/files/node-exporter.service`（`Mamela.systemd_service_from` が指す） |
| 102 の nginx のサイトの設定 | `prod/nginx/files/default`（書いたあと `nginx -t` で確かめ、通れば reload、通らなければ元に戻る） |
| 102 の更新（セキュリティ更新と point release） | 宣言の変更は要らない。新しい更新が出ると plan が版の一覧を示し、承認を待つ |
| ダウンロードするものの sha256 | `lab/k3s/mamela.sum`（`mamela pin` が書く。手で直さない） |

YAML と unit は、そのままのファイルとして編集する。宣言はそれを相対パスで指し、Mamela が評価のときに読む（生成するスクリプトもコミットする生成物もない）。指したファイルはコミットしないと Control Plane で読めない。

## バージョンを更新するとき

1. `lab/k3s/src/config.emel` の版を変える（`K3S_VERSION`、`NODE_EXPORTER_VERSION`）。URL はレシピが版から作る。
2. `mamela pin lab/k3s` を実行する。新しい URL を取得して sha256 を `mamela.sum` に書き、使わなくなった行を消す（GitHub のリリースは GitHub が返す digest とも照合する）。
3. `git diff` で版と `mamela.sum` の差分を確かめて、両方をコミットする。

`mamela pin --check lab/k3s` はネットワークを使わずに、`mamela.sum` に足りない行がないかを確かめる。sum にない URL のまま push すると、plan は MAM-EVAL-0601 で止まり、何も変わらない。

mamelet は Control Plane が配る自前のバイナリで、公開の URL がないので、版と sha256 を `config.emel` に直接書く。配るファイルと宣言の sha256 をそろえる。

