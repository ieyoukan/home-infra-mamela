# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。Mamela を実際の家のインフラで動かしている例として公開している。

- main にある宣言が、家の Control Plane で実際に apply されている（nginx、k3s、HAOS と他の LXC を含む）。どのゲストを Mamela で管理しているかは、このリポジトリで分かる。
- 以前の Terraform と Ansible（[home-infra-public](https://github.com/ieyoukan/home-infra-public)）は、もう使っていない（2026-12 にここへ移行した）。k3s のクラスタの中のアプリは、これまでどおり [home-manifests](https://github.com/ieyoukan/home-manifests)（Argo CD）で管理している。
- Token、鍵、Proxmox の接続先は、ここにはない。どれも Control Plane のホストの設定（`providers.toml`、`site.toml`）にある。
- mamelacd は 1 分ごとに main を確認し、許可した作者の push を同期する。結果は commit status（`mamela/<dir>`）に出る。main に入ったこと（マージか push）が承認で、宣言にできることが増える変更もそのまま apply される（増えたことは `mamela/capabilities: <dir>` の status と webhook で知らせる）。ホストでの承認が要るのは、削除と、ずれを戻す plan だけ。
- 管理するのは pool `mamela-lab` の中（今は Control Plane だけ）と、guard の設定で名指しした既存のゲスト（今は aduki の LXC 102 の nginx 、k3s の VM 201〜203・211、HAOS と稼働中の他の LXC）だけ。ほかのゲストは Foreign で、読むだけ。名指しの手順と記録は [docs/migration.md](docs/migration.md)。
- 同期対象の Pome は `prod/nginx`（本番の 102。引き継いだもので、作り直さない）と `prod/k3s`（本番の k3s。既存のクラスタを引き継いだもので、クラスタ内では Mamela が k3s の版と kubectl などのリンクを管理し、token・`config.yaml`・unit は書かない。Mamela の ADR 0019）、`prod/guests`（HAOS と他の稼働中の LXC）。検証用の `lab/k3s`、`lab/web` は、mochi を片付けたとき（2026-11-23）に VM を Mamela で削除して外した（git の履歴にある）。Pome の名前が stack になる。
- 宣言から消した物の削除は、push では承認されない。status に出る `mamela approve <digest>` を、Control Plane のホストで実行すると削除される（ADR 0013）。
- Terraform と Ansible は使わない。それらで `terraform apply` やプレイブックを今のノードに流すと、Mamela が上げた k3s の版やリンクが古い状態に戻る。

### PR の宣言レビュー

Actions をリポジトリ設定で有効にすると、`Mamela PR review` の job summary に、PR の分岐点からの `mamela.caps`（resource / operation / permission などの増減）と `mamela eval --json`（望ましい Graph）の差分が出る。変更した `prod/*` のスタックが対象で、共有の `prod/common` を変えたら全スタックを見る。生成した caps とコミットした lock が一致しなければ失敗する。

Mamela はコミット SHA で、Emela と Wasmtime は Mamela の `toolchain.lock` で固定する。ツールと `Pome.lock` の依存の取得にはネットワークが要る。取得・検証後の `eval` / `caps` は、依存を取得せず、サイト設定・資格情報・実状態の観測なしで動く（[開発手順](https://github.com/ieyoukan/mamela/blob/ae4f3815da85110688b9b3ed65b42a9b90ee251c/docs/development.md)、[ADR 0021](https://github.com/ieyoukan/mamela/blob/ae4f3815da85110688b9b3ed65b42a9b90ee251c/docs/adr/0021-capabilities-readable-from-code.md)）。

Graph の差分は実 plan ではない。実 plan はサイトの値、provider の観測、ノードの報告、policy に依存する。`plan --snapshot` も外部 provider の観測を置き換えない。同期・健康・最後に反映した版からの capability の短い要約は、追跡ブランチ先頭の `mamela/<dir>`、`mamela/health: <dir>`、`mamela/capabilities: <dir>` で確認する（PR の plan ではない）。実際の操作・削除・drift は Control Plane の plan を読み、承認が必要ならそこで判断する。CI にはインフラの資格情報を置かず、plan・適用・承認は実行しない。


## 編集する場所

`prod/nginx` 、`prod/k3s`、`prod/guests` はそれぞれ独立した宣言（Pome / stack）。いずれも同じリポジトリ内の `prod/common` を参照する。共通 Pome は設定値だけを返し、ルート権限を受け取らない。既存の所有記録と更新順を保つため、スタック名は変えない。`prod/common` は mamelacd の `dirs` に登録しない。共通設定を変更したら必ず全スタックを[検査する](docs/required-declarations.md)。

| 編集したいもの | 場所 |
|---|---|
| Proxmox の共通設定（pool、storage、tag、VMID 範囲） | `prod/common/src/lib.emel` |
| ネットワーク（主 NIC の bridge、IPv4 参照、k3s の参加先） | `prod/common/src/network.emel`。IPv4 とゲートウェイはホスト側の `site.toml` に宣言。[変更手順](docs/required-declarations.md#network)を参照 |
| 共通の容量指定 | `prod/common/src/compute.emel` の `Home.Compute.Shape`。CPU、メモリ（MiB）、起動ディスク（GiB）を指定する |
| 既存 VM と LXC の共通設定 | `prod/common/src/vm.emel` と `prod/common/src/lxc.emel` |
| HAOS の VM と既存の LXC | `prod/guests/src/vm.emel` と `prod/guests/src/lxc.emel`。ゲスト内の OS とアプリ、データの管理は含まない |
| nginx の LXC | `prod/nginx/src/lxc.emel` で CPU・メモリ・swap・rootfs・自動起動・電源を指定 |
| nginx のパッケージ・サービス・ファイル | `prod/nginx/src/main.emel` |
| 102 の nginx のサイトの設定 | `prod/nginx/files/default`（書いたあと `nginx -t` で確かめ、通れば reload、通らなければ元に戻る） |
| k3s の VM | `prod/k3s/src/vm.emel` の `server` と `agents` でコア数、メモリ、起動ディスク、自動起動、電源を指定。ディスクは拡張のみ。CPU・メモリの変更は次回起動まで保留される場合がある |
| 宣言を必須にする範囲 | 各スタックの `mamela.require.toml`。本番の Control Plane でも `[[declaration]]` を強制する。編集後は `mamela-proxmox-review prod/nginx prod/k3s prod/guests` |
| k3s の版 | `prod/k3s/src/main.emel` の `K3s.release_pinned("…")` を変え、`mamela pin prod/k3s`（`mamela.sum`）と `mamela caps --write prod/k3s`（`mamela.caps`）を実行し、`git diff prod/k3s/mamela.caps` で版と sha256 だけが変わったことを確かめて、3 つを一緒に push。上げる順番（server を 1 台ずつ、etcd の全員が健全で直前に etcd のスナップショットを取ってから、次に agent）は K3s Pome が守る。minor は 1 つずつ上げる |
| k3s のノードの kubectl・crictl・ctr | `prod/k3s/src/main.emel` の `K3s.existing_links(...)`（k3s を指すリンク。何も再起動しない） |
| 102 の更新（セキュリティ更新と point release） | 宣言の変更は要らない。新しい更新が出ると plan が版の一覧を示し、承認を待つ（Control Plane のホストで `mamela approve`、または次の push） |

設定ファイルは、そのままのファイルとして編集する。宣言はそれを相対パスで指し、Mamela が評価のときに読む（生成するスクリプトもコミットする生成物もない）。指したファイルはコミットしないと Control Plane で読めない。

宣言は capability で書く（Mamela Pome 0.6.0、Mamela の ADR 0017・0018）。`main` だけが `Mamela.run` から root の `nodes` と `providers` を受け取る。`providers` は Proxmox の Pome に渡し（`Proxmox.site(providers, site(), |px| ...)`）、Pome が自分の provider を開く。Control Plane は、運用者が信用した Pome の版（`mamela.providers.toml` の `[trusted_pomes]`、`Pome.lock` の hash）でなければ警告し、`strict_pins` なら拒否する。`nodes.Machine(node)` はそのマシンだけを開く。レシピ（`fn nginx(m: use Mamela.Packages + Mamela.Services + Mamela.Files)`）は、型に書いた種類しか、渡されたマシンにしか宣言できない（越えればコンパイルで止まる）。何を自動で、何を承認で変えるかは、今までどおり Control Plane の policy が決める。

## 変更と権限をレビューする

[検査ツールの準備](docs/required-declarations.md#review-tools)を済ませ、リポジトリ直下で実行する。

```sh
mamela-proxmox-review prod/nginx prod/k3s prod/guests
mamela check --review prod/k3s
mamela check --review --resource 'NodeService nginx/nginx' prod/nginx
```

設定を変えないリファクタリングでは `mamela-proxmox-review --same-as origin/main prod/nginx prod/k3s prod/guests` を使う。3 スタックの名前、Graph 全体と capability を変更前と照合する。CPU の変更や起動ディスクの縮小指定では必要権限が同じ場合があるため、権限だけで同等性を判断できない。[実験結果と読み方](docs/required-declarations.md#review)を参照。

## バージョンを更新するとき

ダウンロードするもの（k3s、node_exporter など）を宣言するときは、版を変えたあと `mamela pin <dir>` で sha256 を `mamela.sum` に書き、`mamela caps --write <dir>` で `mamela.caps` を更新して、まとめてコミットする（`mamela pin --check <dir>` はネットワークを使わずに確かめる）。GitHub のリリースは、GitHub の digest とリリースのチェックサムファイルが一致すれば本体をダウンロードしない（Mamela 61b1776 以降）。

mamelet は Control Plane が配る自前のバイナリで、公開の URL がないので、版と sha256 を宣言に直接書く（マシンの `m.mamelet(version, sha256)`）。配るファイルと宣言の sha256 をそろえる。

