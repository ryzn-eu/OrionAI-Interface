// rustc --target wasm32-unknown-unknown -O --crate-type cdylib -C strip=symbols magicants/engine.rs -o magicants/engine.wasm
#[no_mangle]
pub extern "C" fn percent(value:f64,total:f64)->f64 {
    if total == 0.0 {0.0} else {100.0*value/total}
}
#[no_mangle]
pub extern "C" fn round_money(value:f64)->f64 {
    (value*100.0).round()/100.0
}
#[no_mangle]
pub extern "C" fn hash_step(hash:u32,byte:u32)->u32 {
    (hash ^ byte).wrapping_mul(16777619)
}
