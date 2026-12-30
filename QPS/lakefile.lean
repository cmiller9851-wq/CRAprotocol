import Lake
open Lake DSL

package «qps» where
  leanOptions := #[
    ⟨`autoImplicit, false⟩
  ]

@[default_target]
lean_lib QPS where
  srcDir := "."
  roots := #[`Synthesis]
