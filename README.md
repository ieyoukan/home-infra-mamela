# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。非公開（宣言にサイトの値が入る）。

- Control Plane が mamelacd でこのリポジトリを pull する。PR に plan がコメントされ、コメントで承認し、マージで反映される（Actions は使わない）。
- 管理するのは mochi の pool `mamela-lab` の中だけ。ほかのノードのゲストは Foreign で、読むだけ。
- 宣言（Pome のディレクトリ）: `lab/k3s`、`lab/web`。Pome の名前が stack になる。
- 宣言から消した物の削除は、Control Plane のホストでの `mamela approve` だけで承認できる（ADR 0013）。
- 既存の Terraform の管理（`home-infra`）は、ここには移していない。Mamela の境界の外にあるため。
