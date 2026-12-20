#!/bin/bash
set -euo pipefail
ulimit -v 1100000
export TMPDIR="$PWD"
test "$(git -C upstream rev-parse HEAD)" = "609eefaa96ac6c51d7b1a3fb29e0ed94d0f3623e"
mkdir -p engine
cp ../snap/src/rinexpress/{core.py,codec.c} engine/
gcc -O3 -std=c11 -fPIC -shared engine/codec.c -o engine/_native.so
# Keep upstream intact. Single-thread variant of task_pool.cpp, retains its Apache header.
sed 's/_threadLimit(std::max(1u, std::thread::hardware_concurrency()) - 1)/_threadLimit(0)/' upstream/support/task_pool.cpp > single_pool.cpp
grep -q '_threadLimit(0)' single_pool.cpp
files=(upstream/preflate_{block_decoder,block_reencoder,block_trees,complevel_estimator,constants,decoder,hash_chain,info,parameter_estimator,parser_config,predictor_state,reencoder,seq_chain,statistical_codec,statistical_model,token,token_predictor,tree_predictor}.cpp)
files+=(upstream/support/{arithmetic_coder,array_helper,bit_helper,bitstream,const_division,huffman_decoder,huffman_encoder,huffman_helper,memstream,outputcachestream}.cpp)
g++ -std=c++17 -DNDEBUG -DZ_SOLO -DNO_GZIP -O3 -fPIC -shared -pthread -Iupstream -Iupstream/support -include cstdint -include cstring -include algorithm -include cstddef bridge.cpp single_pool.cpp "${files[@]}" -o engine/bridge.so
sha256sum engine/*

