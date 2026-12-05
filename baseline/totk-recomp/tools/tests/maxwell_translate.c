#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "shader.h"

static int translate_word(uint64_t word, const char *path, const char *expected) {
    uint64_t code[6] = {0};
    code[1] = word;
    code[2] = 0xe300000000070000ull;  // EXIT @PT
    code[3] = 0xe300000000070000ull;

    ShaderKey key = {0};
    key.glsl = 1;
    ShaderInfo *info = maxwell_translate((const uint8_t *)code, sizeof code, STAGE_COMPUTE, &key);
    if (!info || !info->msl) {
        fprintf(stderr, "translation failed for %016llx: %s\n", (unsigned long long)word,
                info ? info->error : "no result");
        maxwell_free(info);
        return 1;
    }
    if (!strstr(info->msl, expected)) {
        fprintf(stderr, "translation for %016llx lacks expected expression: %s\n",
                (unsigned long long)word, expected);
        fprintf(stderr, "%s\n", info->msl);
        maxwell_free(info);
        return 1;
    }
    FILE *out = fopen(path, "wb");
    if (!out) {
        perror(path);
        maxwell_free(info);
        return 1;
    }
    size_t size = strlen(info->msl);
    int failed = fwrite(info->msl, 1, size, out) != size;
    if (fclose(out) != 0) failed = 1;
    maxwell_free(info);
    return failed;
}

static int rejects_word(uint64_t word, const char *expected_error) {
    uint64_t code[6] = {0};
    code[1] = word;
    code[2] = 0xe300000000070000ull;
    code[3] = 0xe300000000070000ull;
    ShaderKey key = {0};
    key.glsl = 1;
    ShaderInfo *info = maxwell_translate((const uint8_t *)code, sizeof code, STAGE_COMPUTE, &key);
    int ok = info && !info->msl && strstr(info->error, expected_error);
    if (!ok) fprintf(stderr, "unsupported LEA modifier was not rejected: %016llx (%s)\n",
                     (unsigned long long)word, info ? info->error : "no result");
    maxwell_free(info);
    return !ok;
}

static uint64_t fixture[128];
static int fixture_n;
static void ins(uint64_t w) { if(fixture_n%4==0)fixture[fixture_n++]=0;fixture[fixture_n++]=w; }
static uint64_t mov_cb(int d,unsigned off) {return 0x4c98078000070000ull|(2ull<<34)|((uint64_t)(off/4)<<20)|(unsigned)d;}
static uint64_t mov_imm(int d,uint32_t value) {return 0x010000000007f000ull|((uint64_t)value<<20)|(unsigned)d;}
static int save_fixture(const char *dir,const char *name,ShaderKey *key) {
    ins(0xe300000000070000ull);
    ShaderInfo *s=maxwell_translate((const uint8_t*)fixture,fixture_n*8,STAGE_COMPUTE,key);
    if(!s || !s->msl){fprintf(stderr,"%s: %s\n",name,s?s->error:"null");maxwell_free(s);return 1;}
    if(!strcmp(name,"surface_gpu")) {
        if(s->ntex!=5 || !s->tex[0].is_image || s->tex[0].image_size!=6 ||
           !s->tex[1].image_write || !s->tex[2].image_atomic ||
           s->tex[3].image_kind!=2 || s->tex[4].image_kind!=1) {maxwell_free(s);return 1;}
        for(int i=0;i<5;i++)if(s->tex[i].bindless_cbuf!=2 || s->tex[i].bindless_offset!=0x120+i*8){maxwell_free(s);return 1;}
    }
    char path[1024];snprintf(path,sizeof path,"%s/%s.comp",dir,name);FILE *f=fopen(path,"wb");
    if(!f){maxwell_free(s);return 1;}fwrite(s->msl,1,strlen(s->msl),f);fclose(f);maxwell_free(s);return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    char path[1024];
    const uint64_t words[] = {
        0x5bdf7f81f2672525ull,
        0x5bdf7f81f2672727ull,
        0x5bdf7f81f2872722ull,
        0x5bd8000000000000ull | (7ull << 48) | (7ull << 39) | (20ull << 28) |
            (1ull << 37) | (9ull << 20) | (6ull << 8) | (7ull << 16) | 5ull,
    };
    const char *expressions[] = {
        "r38 + uint(((uint64_t(0u) << 32 | uint64_t(r37))) >> 1u)",
        "r38 + uint(((uint64_t(0u) << 32 | uint64_t(r39))) >> 1u)",
        "r40 + uint(((uint64_t(0u) << 32 | uint64_t(r39))) >> 1u)",
        "r9 + uint((0ul - (uint64_t(r7) << 32 | uint64_t(r6))) >> 12u)",
    };
    for (size_t i = 0; i < sizeof words / sizeof words[0]; i++) {
        snprintf(path, sizeof path, "%s/lea_hi_%u.comp", argv[1], (unsigned)i);
        if (translate_word(words[i], path, expressions[i])) return 1;
    }
    // TLD4.PTP: four independent XY byte-lane offsets, plus array and depth
    // compare variants. Dynamic offsets must not become ConstOffsets SPIR-V.
    uint64_t gather = 0xc800000000000000ull | (7ull<<51) | (2ull<<54) |
        (15ull<<31) | (1ull<<29) | (7ull<<16) | (20ull<<20) | (8ull<<8) | 4;
    for (int i = 0; i < 4; ++i) {
        uint64_t word = gather | ((i & 1) ? 1ull<<28 : 0) | ((i & 2) ? 1ull<<50 : 0);
        snprintf(path, sizeof path, "%s/gather_ptp_%d.comp", argv[1], i);
        if (translate_word(word, path, "r20 << 26")) return 1;
    }
    ShaderKey key={0};key.glsl=1;key.attr_kind[3]=2;key.attr_kind[4]=1;
    fixture_n=0;
    ins(mov_cb(16,0x120));
    ins(0xeb10000000000000ull|(7ull<<16)|(16ull<<39)|(6ull<<20)|(255ull<<8));
    ins(mov_imm(8,0));ins(mov_imm(9,0));ins(mov_cb(17,0x128));
    ins(0xeb20000000000000ull|(7ull<<16)|(17ull<<39)|(3ull<<33)|(15ull<<20)|(8ull<<8));
    ins(mov_cb(18,0x130));ins(mov_imm(11,7));
    ins(0xea70000000000000ull|(7ull<<16)|(1ull<<36)|(18ull<<39)|(11ull<<20)|(255ull<<8));
    ins(mov_cb(19,0x138));
    ins(0xeb20000000000000ull|(7ull<<16)|(19ull<<39)|(3ull<<33)|(15ull<<20)|(8ull<<8));
    ins(mov_cb(20,0x140));
    ins(0xeb20000000000000ull|(7ull<<16)|(20ull<<39)|(3ull<<33)|(15ull<<20)|(8ull<<8));
    if(save_fixture(argv[1],"surface_gpu",&key))return 1;
    memset(&key,0,sizeof key);key.glsl=1;fixture_n=0;
    ins(mov_imm(8,0));ins(mov_imm(9,0));ins(mov_imm(20,2));
    // TLDS.2DMS, sample 2, followed by a float surface write.
    ins(0xd200000000000000ull|(6ull<<53)|(7ull<<16)|(20ull<<20)|(8ull<<8)|(7ull<<50)|(2ull<<28)|(1ull<<59));
    ins(mov_cb(16,0x120));
    ins(0xeb20000000000000ull|(7ull<<16)|(16ull<<39)|(3ull<<33)|(15ull<<20)|(8ull<<8));
    if(save_fixture(argv[1],"ms_gpu",&key))return 1;
    snprintf(path,sizeof path,"%s/al2p.comp",argv[1]);
    if(translate_word(0xefa000000807001dull,path,"+ 128u"))return 1;
    if(rejects_word(0xeb20000000000000ull|(7ull<<16)|(15ull<<20)|(3ull<<33)|(16ull<<39),"surface handle is not a fixed cbuf"))return 1;
    if(rejects_word(0xeb20000000000000ull|(7ull<<16)|(7ull<<20)|(3ull<<33),"surface dimension/mask"))return 1;
    if (rejects_word(words[0] | (1ull << 38), "lea hi reg with x/cc/pred")) return 1;
    if (rejects_word(words[0] | (1ull << 47), "lea hi reg with x/cc/pred")) return 1;
    if (rejects_word((words[0] & ~(7ull << 48)) | (6ull << 48), "lea hi reg with x/cc/pred")) return 1;
    puts("Maxwell LEA.HI tests passed");
    return 0;
}
