// PRD §5.2.5: static CRT bridge translation unit (reserved TU; actual pragmas and
// minimal CRT symbol shims live in win/comp_host.cpp and link to static libvcruntime.lib).
namespace { int tb_crt_bridge_marker = 1; }
