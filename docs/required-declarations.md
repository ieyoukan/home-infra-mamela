# 既存ゲストの設定を宣言で維持する

<a id="home-review"></a>
## 検査ツールの準備

`prod/common` の型と設定は Emela で定義する。`cmd/home-review` はこのリポジトリ専用の読み取りツールで、Mamela が出力した Graph、capability、保存済みの観測を検査する。mamelacd の同期や通常の `mamela` の実行にこのツールは不要。

リポジトリ直下で、Go 1.27.3 を用意したビルド環境に依存モジュールを取得する。以降 `scripts/review.sh` は `GOPROXY=off` と `GOTOOLCHAIN=local` で実行する。検査対象の Pome もあらかじめキャッシュしておく。

```sh
go mod download
go mod verify
```

Go を入れないホストでは、同じコミットから対象 OS・CPU 向けにビルドしたバイナリを用意する。下記は同じ OS・CPU の例。別ホストならバイナリを転送し、転送先で `HOME_REVIEW_BIN` に絶対パスを設定する。site や DB の照合にはレビュー済みのバイナリを使う。

```sh
CGO_ENABLED=0 GOPROXY=off go build -mod=readonly -trimpath -o home-review ./cmd/home-review
export HOME_REVIEW_BIN="$PWD/home-review"
```

## 変更前の確認

共通の site とネットワーク、k3s の VM、nginx の LXC とサービスはファイルを分けている。実行単位は `prod/k3s`、`prod/nginx`、`prod/guests`。全スタックで Proxmox Pome 0.4.1 の公開版を使う。ローカル参照の解決には `prod/common` を含む checkout が必要。

1. Mamela のホスト値参照対応版（[変更履歴](https://github.com/ieyoukan/mamela/pull/78)）と、その `toolchain.lock` に一致する Emela と Wasmtime を用意する。本番の Emela は 0.29.1、Wasmtime は 50.0.1。
2. `scripts/check.sh` で全スタックの pin と capability を照合する。必須宣言を無視する旧バイナリも検出する。検証はオフラインで実行する。
3. 初めて管理する項目は、Control Plane 上でレビュー済みの宣言と保存済み観測値を突き合わせる。`baseline` が `mamela eval --json` を呼び、Pome 名に対応する最新の観測を SQLite から読み取り専用で取得する。旧 provider の観測にネットワーク情報がない場合は、新版で DB のコピーに対して plan を作ってから比較する。DB やホストの設定、グラフの出力は Git に置かない。

```sh
set -eo pipefail
for stack in k3s nginx guests; do
  scripts/review.sh baseline "$stack" --db "$MAMELA_DB" --site "$MAMELA_SITE"
done
```

4. 観測日時、所有記録、VMID と配置を確認する。観測が古い場合や意図しない変更がある場合は止める。比較対象はコア数、メモリ、起動ディスク、自動起動、稼働状態、LXC の swap、主 NIC の bridge と宣言した IPv4。最初の移行では保存時点の設定に合わせてから、最新の plan でも変更がないことを確認する。
5. 必要な権限が変わるときは `mamela caps --write` の差分を確認する。lock を更新しても Token の ACL や site の予算上限は変わらない。mamelacd の `capability_expansion = "host"` では、権限が増えた plan の変更にはホストでの承認が要る。

## Control Plane にも条件を置く

`mamela.require.toml` は Git で管理する最低条件。各 VM には k3s の版と CLI リンクが必要になる。nginx は LXC の容量と起動条件に加え、パッケージ、サービス、サイト設定、更新の宣言を維持する。必須宣言に未対応の Control Plane ではこのファイルを検査しない。

Control Plane 側で Git から独立して強制するには、レビュー済みの条件を site.toml に登録する。スタックごとに `[[declaration]]` と `stack = "..."`（Pome.toml の name）を書き、その下に当該 `mamela.require.toml` の `[[require]]` 以下を `[[declaration.require]]` に読み替えて置く。schema は転記しない。最初の登録から一覧外のスタックと旧条件の保存済み plan が止まるため、全スタックを含めて切り替える。移行前の main を評価する間は新しい必須条件を有効にしない。

<a id="network"></a>
## 主 NIC の設定

`prod/common/src/network.emel` で共通 bridge と `site:<ゲスト名>.ipv4` 参照を組み立てる。LXC は `net0`、k3s の VM は `net0` と既存の cloud-init `ipconfig0` を比較する。HAOS は OS 内でアドレスを管理するため bridge だけを宣言する。MAC、VLAN、IPv6、firewall、追加 NIC は変更しない。

Control Plane の `site.toml` の各スタック配下に、参照するゲストごとに次の形で値を宣言する。例示用アドレスを本番に使わないこと。DHCP の場合は `value = "dhcp"`。値は観測や plan に含まれ得るので、秘密情報は入れない。アドレス一覧や DB を Git に含めない。

```toml
[[declaration.bind]]
kind = "ProxmoxLXC"
name = "nginx"
field = "ipv4"
value = "192.0.2.9/24 via 192.0.2.1"
```

VM の kind は `ProxmoxExistingVM`。同じスタックの `[[declaration.require]]` に名前とフィールドを含める。値を変えると以前の plan は失効する。Git の同期だけではホスト側の値は変わらない。

本番は差分を検出し、主 NIC への書き込み権限は通常付けない。実際に変更する場合は [provider の手順](https://github.com/ieyoukan/mamela-proxmox/blob/pome/v0.4.1/docs/lab.md#primary-network) に従う。復旧経路と IP の重複を確認し、対象だけに `allow_network` と必要な ACL を設定する。IPv4 は guard にも同じ値を指定する。対象の停止後に guard と plan を再実行する。起動後は OS 内のアドレスと疎通を確認し、臨時の権限を戻す。cloud-init の設定が一致しても、OS に反映済みとは限らない。

## 継続運用

通常の変更では `vm.emel` または `lxc.emel` の値を編集して `scripts/check.sh` を実行する。既存 VM は再作成しない。起動ディスクは拡張だけで、ゲスト内のパーティションやファイルシステムは別途確認する。CPU、メモリの変更に再起動が必要な場合は別の明示操作として扱う。CSI のボリュームは管理しない。

k3s のバージョンを変えるときは `mamela pin prod/k3s` で sha256 を更新する。既存クラスタの参加トークン、config.yaml、unit、ノードの追加・離脱はこの宣言の管理範囲外。クラスタ内のアプリは引き続き Argo CD が管理する。

<a id="review"></a>
## 既存ゲストの Compute と権限レビュー

同じ容量指定を VM と LXC に渡せる。`Home.Compute.Shape(cpu: 2, memory_mib: 1024, root_gib: 12)` の `root_gib` は VM の起動ディスク、LXC の rootfs を指す。Kubernetes が接続した追加ボリュームは含まない。swap は LXC 固有でゼロも許す。VM の `Network.SiteProfile` はホスト側の IPv4 参照を指定し、`Network.GuestManaged` は IPv4 フィールド自体を省く。どちらも主 NIC の bridge を維持する。

これはこのリポジトリの既存ゲストに限定した型である。VMID、配置、起動条件を保ち、権限を持たない `prod/common` から値を返す。実際の宣言は従来の `Proxmox.NamedVms`、`Proxmox.NamedLxcs` に限定する。新規 VM 作成用のイメージ指定、置き換え、OS の再構築権限は加えない。将来共通 Pome を採用するときも、既存の ID、OS の管理範囲、ネットワーク、起動ディスクと追加ディスクを区別できる版を選ぶ。

### どの差分を見るか

`scripts/check.sh` はクラスタ全体で VMID とノード名がそれぞれ重複していないこと、HAOS には IPv4 を書かず、ほかの既存ゲストは自身の site 参照を使うことを検査する。ノードの登録と revision は名前を使うため、VMID が異なっても同じ名前を共有できない。新しく OS 側で IPv4 を管理する機器を加える場合は、その管理範囲も合わせてレビューする。

`--same-as` はローカルにある比較元のコミットを一時ディレクトリに展開し、同じ評価器で旧宣言と作業ツリーを比較する。Graph のリソース・値・依存関係に加え、スタック名と `mamela check --diff` も確認する。実際に設定を変える PR では通常の `scripts/check.sh` と個別の差分確認を使う。

| 一時コピーに加えた変更 | オフラインで確認した結果 |
|---|---|
| LXC の CPU を 1 から 2 にする | Graph が変わる。権限差分は空 |
| 既存 VM の起動ディスクを 32 GiB から 16 GiB にする | Graph が変わる。権限差分は空。縮小は provider の未対応操作であり、適用可能とは判断できない |
| HAOS の IPv4 をサイト管理にする | configure-vm に VM.Config.Cloudinit が増える。従来の lock とゲスト検査で検出する |
| k3s の VM で IPv4 を管理対象から外す | 必須フィールドが欠け、評価時に MAM-EVAL-0702 となる |
| root_gib を 0 にする | 共通型の検査で評価が停止する |
| 他スタックと同じ VMID を宣言する | 各スタックの評価だけでは衝突を判定できない。全体検査で拒否する |

### どの権限が関係するか

`scripts/review.sh permissions guests` は `mamela check --json` の capability を、観測、リソースごとの操作と要求、順序にまとめる。`--resource 'NodeService nginx/nginx'` のように `mamela caps` の完全なリソース ID で絞れる。lock が一致しないときは要約を止める。

- `Observation` はスタックの観測時に必要な権限。波括弧の残る対象は実環境で確認する。
- `only mamela act --confirm` の操作には別途明示的な実行が必要。権限名だけを見ると、通常の起動と明示操作の停止の両方で同じ `VM.PowerMgmt` が現れる。
- `Unsupported by the provider` はプロバイダーが扱えない操作と理由を示す。ACL を増やしても有効にならない。
- ノード操作は承認された試行の条件や常時修復を許す条件も読む。今回の操作は plan、実際の権限はホスト側の ACL で確認する。表示だけで権限を付与したり lock を更新したりしない。

```sh
scripts/check.sh --same-as origin/main
GOPROXY=off go test ./...
(cd prod/common && emela pome verify && emela test && emela test --target wasm)
```
