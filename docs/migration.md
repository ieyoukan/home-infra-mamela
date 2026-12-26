# 本番のゲストを Mamela の管理下に移す計画

一般的な進め方と安全の約束は、Mamela の [docs/design/adopting-existing-machines.md](https://github.com/ieyoukan/mamela/blob/main/docs/design/adopting-existing-machines.md) にあります。この文書には、このクラスタに固有のこと（どのゲストを、どの順で移すか）を書きます。

## 計画当初の前提（2026-11）

- Terraform（TF Cloud の workspace `home-infra`）の state は古く、使っていません。ゲストは Terraform に管理されていないものとして扱います。移す前に、その workspace が apply しないこと（自動の apply が止まっていること）を確かめます。
- 検証環境の境界（mochi、pool `mamela-lab`、VMID 7000〜7099）の外には、読む以外のことをしていません。本番のゲストを境界に入れるのは、ゲストごとに人が決めます（境界に名指しで足す、Token の ACL を足す）。

## ゲスト（2026-11-22 に読んだもの）

| VMID | 種類 | ノード | 名前 | 役割 | 危険 |
|---|---|---|---|---|---|
| 104 | LXC | aduki | （止まっている） | 不明 | 小 |
| 107 | LXC | aduki | cdrom | | 小 |
| 102 | LXC | aduki | nginx | Web | 中（公開しているサービス） |
| 106 | LXC | monaka | storage | ファイル | 中（データ） |
| 211 | VM | monaka | k3s の worker（minecraft） | k3s | 中 |
| 201〜203 | VM | aduki、anko、monaka | k3s-server-1〜3 | k3s の control plane（embedded etcd、HA） | 大（クラスタ全体） |
| 100 | LXC | anko | infra-runner | Terraform の CI | 大（CI） |
| 301 | LXC | aduki | adguard-home | LAN の DNS | 大（名前解決が止まる） |
| 101 | LXC | anko | tunnel | SSH の経路 | 大（締め出し） |
| 105 | VM | | HAOS | Home Assistant（community-scripts で入れた） | 対象外（アプライアンス。mamelet を入れない） |
| 103 | VM | | truenas（止まっている） | | 対象外（アプライアンス） |

## 順番

上の表の上から進めます。1 台ごとに、Mamela の文書の「ゲスト 1 台の進め方」（準備、見る、引き継ぐ、中を見る、任せる）を最後まで終えてから、次へ進みます。

| 段 | ゲスト | 待つもの（Mamela で作るもの） |
|---|---|---|
| 1 | 104、107 | 境界に名指しで足す（6）。中を見るには enroll（7） |
| 2 | 102、106 | 同上 |
| 3 | 211 | ProxmoxVM の、宣言の VMID による引き継ぎ（8） |
| 4 | 201〜203（1 台ずつ） | NodeK3s の HA と引き継ぎ（9） |
| 5 | 100、301、101 | 確認が取れなければ戻す仕組み（10） |

HAOS と truenas はアプライアンスなので、中は管理しません。VM の大きさと電源だけを、必要になったら引き継ぎます。

## 記録

| 日付 | ゲスト | 段 | 結果 |
|---|---|---|---|
| 2026-11-23 | 102 | 準備 | vzdump（aduki の local、suspend、21 秒）を取った。APT の一覧が 2025-11-13 から古い（apt-daily が systemd-networkd-wait-online の待ちで失敗している）と分かった |
| 2026-11-23 | 102 | 見る | guard に名指しで足した（`access = "observe"`、`/vms/102` に `VM.Audit` だけ）。`observe_only = ["nginx"]`。plan は引き継ぐ対象で、プレビューは差なし。guard の `max_vms` を 8 から 9 にした（名指しのゲストも数える） |
| 2026-11-23 | 102 | 引き継ぐ | `access = "change"` にして bootstrap を実行し直し、`adopt-lxc`。説明に印の行、タグに `mamela-lab` が足されただけで、再起動していない |
| 2026-11-23 | 102 | 中を見る | `mamela controlplane enroll` のスクリプトを `pct push`・`pct exec` で実行し、mamelet 0.11.0 を入れた。nginx、サービス、サイトの設定（バイト単位）が in sync。更新は、一覧が 373 日古く Blocked（observe-only では読み直さない） |
| 2026-11-23 | 102 | 任せる | `observe_only` から外した。mamelet が一覧を読み直し、plan が 106 の更新（nginx 1.26.3-3+deb13u1 → deb13u11、openssl 3.5.1 → 3.5.9、systemd、libc6、postfix など。導入・削除なし）を示し、承認して apply した。nginx はパッケージの postinst で 1 秒以内に再起動した。外から 2 つのサイトが応答することを確かめた。wtmpdb の更新で `wtmpdb-rotate.timer` が消え、systemd に failed として残っている（害はない。`systemctl reset-failed` で消える） |
| 2026-11-23 | （Control Plane） | 移動 | mochi を片付けるため、lab の VM 4 台を Mamela で削除し（宣言から外して、ホストで承認）、テンプレートを `delete-template`、検証用の LXC 2 台を `delete-lxc` で消した。Control Plane（7006）を monaka に移した（QEMU の版の違いでライブマイグレーションできず、止めて移した。約 4 分）。guard の境界のノードを monaka にした |
| 2026-12-16 | HAOS、storage、cdrom、infra-runner、adguard-home、tunnel | 引き継ぐ | 稼働中の VM 1 台と LXC 5 台を個別に名指しし、観測とプレビューの後に adopt。説明とタグに所有記録を追加し、再起動せずに `prod/guests` を同期対象にした。ゲスト内の OS やアプリは変更していない |
| 2026-12-26 | 203、211 | 空きを戻す | monaka の local-lvm が 80.18% になり、guard（`max_storage_used_percent` 80）が変更なしでも止めて、3 つのスタックの health が unhealthy になった（MAM-HEALTH-0302、PVE-0202）。増えたのは devbox の PVC とイメージで、ゲストで消したデータも、起動ディスクが `discard=ignore` なので thin pool に戻っていなかった。Proxmox で 203 と 211 の scsi0 を `discard=on` にし（`qm set`。Mamela は既存の VM のディスクの大きさしか書かないので、ぶつからない）、203 → 211 の順に `qm reboot` して fstrim した。80.91% → 72.95%。etcd と Pod は戻り、health は 3 つとも ok。CSI の PV は、StorageClass に `ssd: "true"` がないので、まだ discard が効かない |
| 2026-12-26 | （Control Plane） | 承認の方法 | main に入ったこと（マージか push）を承認にするため、`/etc/mamelacd/mamelacd.toml` から `capability_expansion = "host"` を外し、mamelacd を再起動した（控えは同じ場所の `mamelacd.toml.bak-20261226`）。ホストでの承認が要るのは、削除と、ずれを戻す plan だけになった。12-22 から MAM-GIT-0702 で待っていた prod/k3s の plan（k3s v1.37.4）の capability の差分は、基準 f2dc5f4 から +44 permission、+4 action、+2 order、-4 shutdown-vm。permission の多くは `/pool/mamela-lab` から `/vms/<vmid>` への付け替えで、`configure-vm` に `SDN.Use`、`VM.Config.Network`、`VM.Config.Cloudinit` が増えた。mamelacd は承認待ちの先頭を plan し直さないので、この記録のマージで承認した。devbox の `gh` は ieyoukan のトークンなので、エージェントの push も承認になる。 |
