#version 450
#extension GL_GOOGLE_include_directive : enable

#define A_GPU 1
#define A_GLSL 1
#include "ffx_a.h"

layout(push_constant) uniform S {
    vec4 vp;
    vec4 dst;
    vec4 uv;
    float flip;
    float sharp;
    uint pad0;
    uint pad1;
    uvec4 con0;
    uvec4 con1;
    uvec4 con2;
    uvec4 con3;
} s;

layout(set = 0, binding = 0) uniform sampler2D ps0;
layout(location = 0) in vec4 vTex;
layout(location = 0) out vec4 outColor;

#define FSR_EASU_F 1
AF4 FsrEasuRF(AF2 p) {
    vec2 halfTexel = 0.5 / vec2(textureSize(ps0, 0));
    return textureGather(ps0, clamp(p, s.uv.xy + halfTexel, s.uv.zw - halfTexel), 0);
}
AF4 FsrEasuGF(AF2 p) {
    vec2 halfTexel = 0.5 / vec2(textureSize(ps0, 0));
    return textureGather(ps0, clamp(p, s.uv.xy + halfTexel, s.uv.zw - halfTexel), 1);
}
AF4 FsrEasuBF(AF2 p) {
    vec2 halfTexel = 0.5 / vec2(textureSize(ps0, 0));
    return textureGather(ps0, clamp(p, s.uv.xy + halfTexel, s.uv.zw - halfTexel), 2);
}
#include "ffx_fsr1.h"

void main() {
    AF3 color;
    AU2 outputPixel = AU2(gl_FragCoord.xy) - AU2(s.vp.xy);
    if (s.flip > 0.5) outputPixel.y = AU1(s.vp.w - 1.0) - outputPixel.y;
    FsrEasuF(color, outputPixel, s.con0, s.con1, s.con2, s.con3);
    outColor = AF4(color, 1.0);
}