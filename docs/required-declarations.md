# 既存ゲストの設定を宣言で維持する

## 変更前の確認

共通の site とネットワーク、k3s の VM、nginx の LXC とサービスはファイルを分けている。実行単位は `prod/k3s`、`prod/nginx`、`prod/guests`。全スタックで Proxmox Pome 0.4.1 の公開版を使う。ローカル参照の解決には `prod/common` を含む checkout が必要。

1. Mamela のホスト値参照対応版（[変更履歴](https://github.com/ieyoukan/mamela/pull/78)）と、その `toolchain.lock` に一致する Emela と Wasmtime を用意する。本番の Emela は 0.29.1、Wasmtime は 50.0.1。
2. `scripts/check.sh` で全スタックの pin と capability を照合する。必須宣言を無視する旧バイナリも検出する。検証はオフラインで実行する。
3. 初めて管理する項目は、Control Plane 上でレビュー済みのグラフと保存済み観測値を突き合わせる。旧 provider の観測にネットワーク情報がない場合は、新版で DB のコピーに対して plan を作ってから比較する。Python 3.11 以降が必要。DB は読み取り専用で開く。DB やホストの設定、グラフの出力は Git に置かない。

```sh
set -eo pipefail
for stack in k3s nginx guests; do
  mamela eval --json "prod/$stack" | python3 scripts/verify_baseline.py "$MAMELA_DB" "$stack" --site "$MAMELA_SITE"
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
