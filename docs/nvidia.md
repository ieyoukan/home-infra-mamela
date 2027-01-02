# k3s-worker-1（VM 211）の NVIDIA 更新

`prod/k3s/src/nvidia.emel` で、既に導入した Ubuntu のドライバー一式と署名済みモジュールの APT 候補を固定する。稼働中のモジュールはパッケージの更新だけでは入れ替わらない。ライブラリだけが先に切り替わると、既存のコンテナは動いていても次に GPU を使うコンテナが起動できない。

`prod/k3s/src/main.emel` は次の権限を、それぞれ worker にだけ渡す。片方を変更しても、もう片方の対象は変わらない。

- `Nvidia.pin` → `NodeAptPin` / `linux.pin-packages`。`/etc/apt/preferences.d/00-mamela-pin.pref` で指定版を優先度 990、他の版を -1 にする。
- `Nvidia.exclude` → `NodeUnattendedUpgradeExclusion` / `linux.exclude-automatic-upgrades`。`/etc/apt/apt.conf.d/99mamela-exclusions` で NVIDIA 系の接頭辞を `Unattended-Upgrade::Package-Blacklist` に追加する。旧 ABI 向けと Container Toolkit も含む。**セキュリティ更新も止まる**ので、更新情報を確認し保守枠でまとめて上げる。他のパッケージの自動更新は止めない。

## 初回の取り込み

1. Control Plane、次に worker の mamelet を `apt-pin` v1 と `unattended-exclusion` v1 の対応版にする。既存の plan は作り直す。`mamela caps --check prod/k3s` と `mamela pin --check prod/k3s` を確認する。
2. `dpkg-query -W 'nvidia-*' 'libnvidia-*' 'linux-*-nvidia-*' 'xserver-xorg-video-nvidia-*'` の導入済みの版を宣言と照合する。`modinfo -k 6.8.0-163-generic -F version nvidia` は次に起動するカーネルを指定する例。版と initrd の有無を確かめ、ロード済みの版（`cat /sys/module/nvidia/version`）や `nvidia-smi` が合わなければ先に保守枠で復旧する。設定を書くだけでは直らない。
3. APT 処理の走っていない時間に、Control Plane で `mamela guard prod/k3s` と `mamela plan prod/k3s`。観測待ちなら再 plan。保留中の他の変更や既存ファイルの上書き、VM の変更、再起動、パッケージ操作があれば進めない。**main へのマージが plan 全体の承認になり得る**。初回は上記 2 ファイルの作成だけで、サービス停止・再起動は不要。
4. 適用後は `apt-cache policy libnvidia-compute-580 nvidia-headless-no-dkms-580 linux-modules-nvidia-580-generic`、`apt-config dump | grep Package-Blacklist`、`sudo unattended-upgrade --dry-run --debug` で競合や除外漏れがないか確認する。既存の別設定は上書きしない。片方だけ書けた場合は再観測して再 plan。

## 固定・除外の解除

`pins` から 1 件外せばその指定だけを解除する。全件解除は `main.emel` の `Nvidia.pin` を呼び出す `with` ブロックを外すか `pins` を空にする。除外は別のため、必要な間は `Nvidia.exclude` を残す。除外の解除も同様。`mamela caps --write prod/k3s` の差分を確認する。

worker が宣言にある間に解除する。最後の 1 件を外すと Mamela が作った対象ファイルだけが削除計画に載る。削除は push 同期だけでは承認されない。Control Plane ホストで plan を確認し、別途承認する。`removal = "retain"` なら保持。手動作成・外部編集されたファイルは自動で引き取ったり消したりしない。APT の候補と除外の両方を再確認する。

## ドライバーまたはカーネルを上げるとき

- DKMS ではなく `linux-modules-nvidia-580-generic` を使用。`linux-image-virtual` の更新は止めていない。**再起動のたびに次のカーネルの NVIDIA モジュールとユーザー空間の版を照合する**。合うモジュールがなければそのカーネルを起動しない。
- 次の版を配布元で確認し、ドライバー、ファームウェア、対象 ABI、モジュールと署名を一緒に変更する。`mamela caps --write prod/k3s` の差分もレビュー。除外は維持する。保守枠内で設定を反映し、管理者が APT のシミュレーションで削除・競合がないことを確かめて全対象を一緒に更新する。Mamela が見るのはポリシーであり、実際の導入・版の修復はしない。
- GPU 利用を止め、更新後は新しいモジュールと initrd を確かめて管理者が VM を再起動する。worker 上の DB、devbox、Android Lab、3D Scanner 等も停止する。devbox 以外から復旧を確認できるようにしておく。
- 起動後に `uname -r`、`nvidia-smi`、`systemctl status nvidia-cdi-refresh.path nvidia-cdi-refresh.service`、`nvidia-ctk cdi list` と `/run/cdi/nvidia.yaml` の参照先を確認する。既存の path と起動時の oneshot による再生成に依存する。古ければ版の一致を確認してから `sudo systemctl restart nvidia-cdi-refresh.service` で再生成し、GPU Pod の起動と処理を確認する。これらの操作や正常性の判定は宣言に含まない。

## PCI パススルーの取り込み条件

ゲストからは Proxmox のマッピング名とオプションは分からない。現在は `hostpci` と `machine` を省略し、変更しない。取り込み前に monaka で次の 2 つを比較する。

```sh
qm config 211 --current 1 | grep -E '^(machine|hostpci[0-9]+):'
qm config 211 | grep -E '^(machine|hostpci[0-9]+):'
```

現行と次回起動時が異なる場合は保留の原因を先に確認する。Proxmox Pome v0.4.1 はマッピング指定のみ。生アドレスや ROM ファイル付きならそのまま取り込めない。マッピングへの切り替えと停止・起動は別途承認が必要。`hostpci` は個別のスロットではなく全体を所有する。`Some([])` は全解除なので使わない。

マッピング指定なら全スロットと各フラグを照合し、`prod/k3s/src/vm.emel` の worker のみで既存の `member` を `Proxmox.ExistingVm` で拡張する。guard の `mappings`、対象だけへの `Mapping.Use` と `VM.Config.HWType`、PCIe の場合は q35 を確認する。`mamela.caps` の再生成後、Control Plane の plan で `configure-vm`・デバイス削除・保留のいずれも出ないことを取り込み条件にする。