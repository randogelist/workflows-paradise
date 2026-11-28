/* Historical marked-winner reverse routes for the translated V2 rule.
 * Build: cc -std=c11 -O3 -Wall -Wextra -Wpedantic BitcoinReverseRoutes.c -o audit -lcrypto
 * ./audit check
 * ./audit audit headers.bin [first_height]
 * The input consists of chronological raw 80-byte Bitcoin headers. Linkage and
 * each declared proof-of-work target are checked, not timestamps, Merkle roots
 * or the network's height-dependent retarget schedule. Anchor the chain externally.
 */
#define OPENSSL_API_COMPAT 0x10100000L
#include <openssl/sha.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <stdbool.h>

typedef struct { unsigned char b[32]; } Digest;
enum { CUBE = 256, BITS = 8, PAIRS = 28, HIST = 29, PERMS = 4095 };

static void need(bool ok, const char *why) {
    if (!ok) { fprintf(stderr, "audit error: %s\n", why); exit(EXIT_FAILURE); }
}
static uint32_t le32(const unsigned char *b) {
    return (uint32_t)b[0] | ((uint32_t)b[1]<<8) | ((uint32_t)b[2]<<16) | ((uint32_t)b[3]<<24);
}
static int compare(const unsigned char *a, const unsigned char *b, unsigned bytes) {
    while (bytes) {
        --bytes;
        if (a[bytes] != b[bytes]) return (int)a[bytes]-(int)b[bytes];
    }
    return 0;
}
static bool below(const Digest *v, const Digest *t) { return compare(v->b,t->b,32)<=0; }
static void sum257(const Digest *a, const Digest *b, unsigned char out[33]) {
    unsigned carry=0;
    for (unsigned i=0;i<32;++i) {
        unsigned val=(unsigned)a->b[i]+b->b[i]+carry;
        out[i]=(unsigned char)val;
        carry=val>>8;
    }
    out[32]=(unsigned char)carry;
}
static void hex32(const unsigned char a[32], bool reverse, char out[65]) {
    static const char alphabet[]="0123456789abcdef";
    for (unsigned i=0;i<32;++i) {
        unsigned v=a[reverse ? 31-i : i];
        out[2*i]=alphabet[v>>4]; out[2*i+1]=alphabet[v&15];
    }
    out[64]='\0';
}
static bool read_target(uint32_t bits,Digest *out) {
    uint32_t exponent=bits>>24, coeff=bits&0x007fffffU;
    if (!coeff || (bits&0x00800000U) || exponent>34 ||
        (coeff>0xff && exponent>33) || (coeff>0xffff && exponent>32)) return false;
    memset(out,0,sizeof *out);
    if (exponent<=3) {
        coeff>>=8*(3-exponent);
        if (!coeff) return false;
        for(unsigned k=0;k<3;++k) out->b[k]=(unsigned char)(coeff>>(8*k));
    } else {
        for(unsigned k=0;k<3 && exponent-3+k<32;++k)
            out->b[exponent-3+k]=(unsigned char)(coeff>>(8*k));
    }
    /* Bitcoin mainnet powLimit is 00000000ffffffff... in display order. */
    return !(out->b[28] || out->b[29] || out->b[30] || out->b[31]);
}
static void make_cube(const unsigned char header[80],Digest values[CUBE]) {
    SHA256_CTX prefix, inner, outer;
    unsigned char suffix[16], tmp[32];
    memcpy(suffix,header+64,16);
    need(SHA256_Init(&prefix) && SHA256_Update(&prefix,header,64),"sha256 prefix");
    for(unsigned x=0;x<CUBE;++x) {
        suffix[12]=(unsigned char)x;
        inner=prefix;
        need(SHA256_Update(&inner,suffix,16) && SHA256_Final(tmp,&inner) && SHA256_Init(&outer)
             && SHA256_Update(&outer,tmp,32) && SHA256_Final(values[x].b,&outer),"sha256d");
    }
}
/* Ties are broken by the index of the relative one-bit mask. */
static int route(const Digest *v,const Digest *t,unsigned anchor) {
    if(below(&v[anchor],t)) return -1;
    unsigned best=CUBE, second=CUBE;
    for(unsigned k=0;k<BITS;++k) {
        unsigned n=anchor^(1U<<k);
        if(below(&v[n],t)) return -1;
        if(best==CUBE || compare(v[n].b,v[best].b,32)<0) {
            second=best; best=n;
        } else if(second==CUBE || compare(v[n].b,v[second].b,32)<0) {
            second=n;
        }
    }
    unsigned char lhs[33],rhs[33];
    sum257(&v[best],&v[second],lhs); sum257(&v[anchor],t,rhs);
    return compare(lhs,rhs,33)<=0 ? (int)(anchor^best^second) : -1;
}
static bool distance_two(unsigned mask) {
    if (!mask) return false;
    mask &= mask-1;
    return mask && !(mask&(mask-1));
}
typedef struct { unsigned gated,p,routes,j,e; } Counts;
static Counts evaluate(const Digest v[CUBE],const Digest *t,unsigned mark) {
    Counts c={0};
    for(unsigned b=0;b<CUBE;++b) {
        c.p+=below(&v[b],t);
        int n=route(v,t,b);
        if(n<0)continue;
        c.gated++;
        c.routes+=below(&v[n],t);
        c.j+=(unsigned)n==mark;
        c.e+=distance_two(b^mark);
    }
    return c;
}
static uint64_t next64(uint64_t *s) {
    uint64_t z=(*s+=UINT64_C(0x9e3779b97f4a7c15));
    z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);
    z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);
    return z^(z>>31);
}
static unsigned bounded(uint64_t *rng,unsigned range) {
    uint64_t threshold=(UINT64_C(0)-(uint64_t)range)%range;
    uint64_t val;
    do { val=next64(rng); } while(val<threshold);
    return (unsigned)(val%range);
}
static void shuffle(Digest v[CUBE],unsigned mark,uint64_t seed) {
    /* Fisher-Yates on the 255 positions other than mark; rejection removes modulo bias. */
    for(unsigned i=CUBE-2;i>0;--i) {
        unsigned j=bounded(&seed,i+1);
        unsigned a=i+(i>=mark), b=j+(j>=mark);
        Digest tmp=v[a]; v[a]=v[b]; v[b]=tmp;
    }
}
typedef struct { unsigned j, e; } Reverse;
static Reverse inbound(const Digest v[CUBE],const Digest *t,unsigned mark) {
    Reverse r={0};
    for(unsigned i=0;i<BITS;++i) for(unsigned j=i+1;j<BITS;++j) {
        unsigned anchor=mark^(1U<<i)^(1U<<j);
        int n=route(v,t,anchor);
        r.e+=n>=0; r.j+=n==(int)mark;
    }
    return r;
}
/* In the synthetic tests, scalar digests in the low word make the geometry transparent. */
static Digest small(unsigned v) {
    Digest d={{0}}; d.b[0]=(unsigned char)v; d.b[1]=(unsigned char)(v>>8); return d;
}
static unsigned weight(unsigned n) {
    unsigned count=0;
    while(n) { n&=n-1; ++count; }
    return count;
}
/* Exact common gate probability when the 255 nonmarked digests are relabelled
 * uniformly. These are exactly the 9 available probe values of each predecessor.
 * The resulting fraction is also E[J] after summing over all 28 predecessors.
 * Both denominator and each numerator fit in uint64_t at this cube size. */
static int sort_digest(const void *pa,const void *pb) {
    const Digest *a=pa,*b=pb;
    return compare(a->b,b->b,32);
}
static uint64_t choose(unsigned n,unsigned k) {
    if(n<k)return 0;
    uint64_t c=1;
    for(unsigned i=1;i<=k;++i)c=c*(n-k+i)/i;
    return c;
}
static uint64_t exact_mean_numerator(const Digest cube[CUBE],const Digest *t,unsigned mark) {
    Digest f[CUBE];
    unsigned m=0;
    for(unsigned x=0;x<CUBE;++x)if(x!=mark && !below(&cube[x],t))f[m++]=cube[x];
    qsort(f,m,sizeof *f,sort_digest);
    unsigned char shifted[CUBE][33];
    for(unsigned a=0;a<m;++a)sum257(&f[a],t,shifted[a]);
    uint64_t numerator=0;
    for(unsigned j=1;j+8<=m;++j) {
        uint64_t remaining=choose(m-j-2,6);
        for(unsigned i=0;i<j;++i) {
            unsigned char sum[33]; sum257(&f[i],&f[j],sum);
            unsigned lo=j+1,hi=m;
            while(lo<hi) {
                unsigned mid=lo+(hi-lo)/2;
                if(compare(shifted[mid],sum,33)<0)lo=mid+1;else hi=mid;
            }
            numerator+=remaining*(m-lo);
        }
    }
    return numerator;
}
typedef struct {unsigned mark; Counts c; uint64_t mean_numerator;} HeaderRow;
typedef struct {
    uint64_t blocks,gated,p,routes,gp,j,e,multiple,s1,s2,hist[HIST];
    int64_t z,zz,x,xx, all_local_num, all_local_num_sq;
} Stats;
static void update(Stats *s,Counts c,unsigned r1,unsigned r2) {
    int64_t z=28*(int64_t)c.j-c.e, x=2*(int64_t)c.j-r1-r2;
    int64_t local=247*(int64_t)c.routes-(int64_t)c.gated*c.p;
    ++s->blocks; s->gated+=c.gated; s->p+=c.p; s->routes+=c.routes;
    s->gp+=(uint64_t)c.gated*c.p; s->j+=c.j; s->e+=c.e;
    s->multiple+=c.p>1; s->s1+=r1; s->s2+=r2; ++s->hist[c.j];
    s->z+=z; s->zz+=z*z; s->x+=x; s->xx+=x*x;
    s->all_local_num+=local; s->all_local_num_sq+=local*local;
}
static void print_stats(const Stats *s) {
    printf("{\"blocks\":%"PRIu64",\"gated_anchors\":%"PRIu64",\"pass_sites\":%"PRIu64
           ",\"passing_routes\":%"PRIu64",\"gates_times_pass_sites\":%"PRIu64
           ",\"marked_routes\":%"PRIu64",\"marked_eligible_predecessors\":%"PRIu64
           ",\"marked_two_bit_x\":%"PRId64",\"marked_two_bit_x_sq\":%"PRId64
           ",\"sham1_routes\":%"PRIu64",\"sham2_routes\":%"PRIu64
           ",\"shuffle_x\":%"PRId64",\"shuffle_x_sq\":%"PRId64
           ",\"local_uniform_num\":%"PRId64",\"local_uniform_num_sq\":%"PRId64
           ",\"multiple_pass_cubes\":%"PRIu64",\"marked_histogram\":[",
           s->blocks,s->gated,s->p,s->routes,s->gp,s->j,s->e,s->z,s->zz,s->s1,s->s2,
           s->x,s->xx,s->all_local_num,s->all_local_num_sq,s->multiple);
    for(unsigned i=0;i<HIST;++i)printf("%s%"PRIu64,i?",":"",s->hist[i]);
    fputs("]}",stdout);
}
static uint64_t parse_height(const char *s) {
    char *end=NULL;
    errno=0;
    need(*s && strspn(s,"0123456789")==strlen(s),"first_height");
    uint64_t h=strtoull(s,&end,10);
    need(!errno && end && !*end && h<=UINT32_MAX,"first_height"); return h;
}
static void audit(const char *path,uint64_t start) {
    FILE *file=fopen(path,"rb"); need(file!=NULL,"open headers");
    need(fseek(file,0,SEEK_END)==0,"seek headers");
    long length=ftell(file); need(length>0 && length%80==0,"header length");
    uint64_t blocks=(uint64_t)length/80;
    need(blocks<=UINT64_C(10000) && start+blocks-1<=UINT32_MAX,"height range");
    rewind(file);
    Stats all={0}, halves[2]={{0}};
    int64_t permutation_z[PERMS]={0};
    HeaderRow *rows=calloc((size_t)blocks,sizeof *rows); need(rows!=NULL,"allocate rows");
    SHA256_CTX stream; need(SHA256_Init(&stream)==1,"file SHA256");
    Digest previous={{0}};
    char first[65],first_prev[65],last[65],file_hex[65];
    for(uint64_t i=0;i<blocks;++i) {
        unsigned char header[80];
        need(fread(header,1,80,file)==80 && SHA256_Update(&stream,header,80),"short read");
        if(i)need(memcmp(header+4,previous.b,32)==0,"broken linkage");
        Digest target,values[CUBE],copy[CUBE];
        need(read_target(le32(header+72),&target),"invalid target");
        unsigned mark=header[76];
        make_cube(header,values);
        need(below(&values[mark],&target),"published nonce misses target");
        previous=values[mark];
        if(!i) { hex32(previous.b,true,first); hex32(header+4,true,first_prev); }
        Counts c=evaluate(values,&target,mark);
        Reverse obs=inbound(values,&target,mark);
        need(c.j==obs.j && c.e==obs.e && c.j<=c.e && c.e<=28 && c.routes>=c.j && c.p>=1,
             "route/cube accounting");
        rows[i]=(HeaderRow){mark,c,exact_mean_numerator(values,&target,mark)};
        unsigned sham[2]={0};
        for(unsigned k=0;k<PERMS;++k) {
            memcpy(copy,values,sizeof copy);
            uint64_t seed=UINT64_C(0x910ed6942387ac52) ^ (((start+i)<<16) | k);
            shuffle(copy,mark,seed);
            Reverse rep=inbound(copy,&target,mark);
            permutation_z[k]+=28*(int64_t)rep.j-rep.e;
            if(k<2)sham[k]=rep.j;
        }
        update(&all,c,sham[0],sham[1]); update(&halves[i>=blocks/2],c,sham[0],sham[1]);
    }
    need(fgetc(file)==EOF && !ferror(file) && fclose(file)==0,"header file changed");
    unsigned char file_digest[32];
    need(SHA256_Final(file_digest,&stream),"file SHA256");
    hex32(file_digest,false,file_hex); hex32(previous.b,true,last);
    printf("{\"protocol\":\"bitcoin-reverse-routes-v1\",\"first_height\":%"PRIu64
           ",\"last_height\":%"PRIu64",\"blocks\":%"PRIu64",\"first_hash\":\"%s\","
           "\"last_hash\":\"%s\",\"first_prev_hash\":\"%s\",\"dataset_sha256\":\"%s\",\"totals\":",
           start,start+blocks-1,blocks,first,last,first_prev,file_hex);
    print_stats(&all); fputs(",\"halves\":[",stdout); print_stats(&halves[0]);
    fputc(',',stdout);print_stats(&halves[1]);
    printf("],\"exact_mean_denominator\":\"%"PRIu64"\",\"by_header\":[",255*choose(254,8));
    for(uint64_t i=0;i<blocks;++i) {
        HeaderRow *r=&rows[i];
        printf("%s{\"height\":%"PRIu64",\"marked_low_byte\":%u,\"gates\":%u,\"pass_sites\":%u,"
               "\"passing_routes\":%u,\"marked_routes\":%u,\"marked_eligible_predecessors\":%u,"
               "\"exact_mean_numerator\":\"%"PRIu64"\"}",
               i?",":"",start+i,r->mark,r->c.gated,r->c.p,r->c.routes,r->c.j,r->c.e,r->mean_numerator);
    }
    fputs("],\"permutation_z\":[",stdout);
    for(unsigned k=0;k<PERMS;++k)printf("%s%"PRId64,k?",":"",permutation_z[k]);
    puts("]}"); free(rows);
}
static void check(void) {
    Digest t, vals[CUBE];
    need(read_target(0x1d00ffffU,&t) && t.b[26]==0xff && t.b[27]==0xff && t.b[28]==0,
         "reference nBits");
    need(!read_target(0x1d80ffffU,&t) && !read_target(0x23000001U,&t) &&
         !read_target(0x1d010000U,&t) && !read_target(0x01000001U,&t),"invalid nBits");
    need(read_target(0x02008000U,&t) && t.b[0]==128,"small nBits");
    t=small(0);
    /* Nine nonmarked failed values all equal 1 except one high anchor.
       Among fixed subsets of nine failures only that anchor can open the gate. */
    memset(vals,0,sizeof vals);
    for(unsigned k=1;k<=8;++k)vals[k]=small(1);
    vals[9]=small(3);
    need(exact_mean_numerator(vals,&t,0)==1,"conditional expectation fixture");
    unsigned char h[80]={0}; make_cube(h,vals); char known[65]; hex32(vals[0].b,false,known);
    need(!strcmp(known,"4be7570e8f70eb093640c8468274ba759745a7aa2b7d25ab1e0421b259845014"),"reference hash");
    for(unsigned mark=0;mark<=255;mark+=255) {
        t=small(0);
        for(unsigned j=0;j<CUBE;++j)vals[j]=small(weight(mark^j));
        Counts c=evaluate(vals,&t,mark);
        need(c.gated==28 && c.j==28 && c.e==28 && c.routes==28 && c.p==1 &&
             inbound(vals,&t,mark).j==28,"distance shell fixture");
    }
    t=small(0);
    for(unsigned j=0;j<CUBE;++j)vals[j]=small(10);
    vals[42]=small(30);
    need(route(vals,&t,42)==(42^1^2),"tie order");
    for(unsigned j=0;j<CUBE;++j)vals[j]=small(j);
    Digest before=vals[134];
    shuffle(vals,134,43);bool seen[CUBE]={0};
    for(unsigned j=0;j<CUBE;++j) {
        unsigned n=vals[j].b[0]; need(!seen[n],"shuffle bijection"); seen[n]=true;
    }
    need(!memcmp(before.b,vals[134].b,32),"marked value changed");
    Digest a,b; memset(&a,255,sizeof a); b=small(1); unsigned char g[33];
    sum257(&a,&b,g); need(g[32]==1 && g[0]==0 && g[31]==0,"257-bit carry");
    puts("PASS: SHA256d, compact targets, gate ties, reversed routes and marked shuffles.");
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"check")) {check();return 0;}
    if((argc==3 || argc==4) && !strcmp(argv[1],"audit")) {audit(argv[2],argc==4?parse_height(argv[3]):0);return 0;}
    fprintf(stderr,"Usage: %s check | audit headers.bin [first_height]\n",argv[0]);return 2;
}
