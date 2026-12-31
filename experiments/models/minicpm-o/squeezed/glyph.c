// Local rasterization only. CoreText shapes the caller's known string, no OCR.
#include <CoreText/CoreText.h>
#include <CoreGraphics/CoreGraphics.h>
#include <math.h>
#include <string.h>

// Writes a white on black line. Return advance, or -1 on error.
double render_query_text(const char *utf8, const char *family, double size, int bold,
                         double phase, int width, int height, uint8_t *buffer) {
    double result = -1;
    CFStringRef name = CFStringCreateWithCString(NULL, family, kCFStringEncodingUTF8);
    CFStringRef text = CFStringCreateWithCString(NULL, utf8, kCFStringEncodingUTF8);
    CTFontRef font = NULL;
    if (name && text) {
        if (family[0]) font = CTFontCreateWithName(name, size, NULL);
        else font = CTFontCreateUIFontForLanguage(kCTFontUIFontSystem, size, NULL);
    }
    if (font && bold) {
        CTFontRef heavy = CTFontCreateCopyWithSymbolicTraits(font, size, NULL, kCTFontBoldTrait, kCTFontBoldTrait);
        if (heavy) {
            CFRelease(font);
            font = heavy;
        }
    }
    if (font) {
        CGColorSpaceRef color = CGColorSpaceCreateDeviceGray();
        CGContextRef ctx = CGBitmapContextCreate(buffer, width, height, 8, width, color, kCGImageAlphaNone);
        if (ctx) {
            CGContextSetGrayFillColor(ctx, 1, 1);
            CGContextSetShouldSmoothFonts(ctx, false);
            CGContextSetAllowsFontSubpixelPositioning(ctx, true);
            CGContextSetShouldSubpixelPositionFonts(ctx, true);
            CGContextSetShouldSubpixelQuantizeFonts(ctx, false);
            CGContextSetTextPosition(ctx, 4 + phase, round(size * 0.6) + 1);
            const void *keys[] = {kCTFontAttributeName, kCTForegroundColorFromContextAttributeName};
            const void *values[] = {font, kCFBooleanTrue};
            CFDictionaryRef attributes = CFDictionaryCreate(NULL, keys, values, 2, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
            CFAttributedStringRef line_text = CFAttributedStringCreate(NULL, text, attributes);
            CTLineRef line = CTLineCreateWithAttributedString(line_text);
            result = CTLineGetTypographicBounds(line, NULL, NULL, NULL);
            CTLineDraw(line, ctx);
            CFRelease(line);
            CFRelease(line_text);
            CFRelease(attributes);
            CGContextRelease(ctx);
        }
        CGColorSpaceRelease(color);
        CFRelease(font);
    }
    if (name) CFRelease(name);
    if (text) CFRelease(text);
    return result;
}


/*
 * Reusable normalized correlation over a fixed screenshot. OpenCV supplies
 * uncentered cross-correlation. Prefix sums for the source live across
 * queries. Squared sums use unsigned modular arithmetic. This routine limits
 * the template area to 65535 pixels.
 */
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <float.h>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

typedef struct {
    float score;
    int32_t x, y;
} Peak;

typedef struct {
    unsigned n;
    double mean, var, cutoff;
    float threshold;
    Peak first;
    Peak list[4096];
    int size;
} Scan;

static inline void consider(Scan *scan, int x, int y, float dot, uint32_t sum, uint32_t sq) {
    // Recheck the centered dot product in double precision, handling flat
    // patches and rounding near unit magnitude like normalized matching.
    double var=(double)sq-(double)sum*sum/scan->n;
    if (var<=fmin(.5,10*FLT_EPSILON*sq)) return;
    double numerator=(double)dot-scan->mean*sum;
    double sqr=numerator*numerator;
    if (sqr<scan->cutoff*var*scan->var) return;
    double denom=sqrt(var*scan->var);
    double value=fabs(numerator);
    if (value>=denom*1.125) return;
    float corr=fmin(1.,value/denom);
    Peak peak={corr,x,y};
    if (corr>scan->first.score) {
        scan->first=peak;
        scan->cutoff=fmin(.45*.45,corr*corr);
    }
    if (corr>=scan->threshold && scan->size<4096) scan->list[scan->size++]=peak;
}

static inline uint32_t rectangle(const uint32_t *top,const uint32_t *bottom,int x,int width) {
    return bottom[x+width]-bottom[x]-top[x+width]+top[x];
}

int top_corr(const uint32_t *isum, const uint32_t *isq, int stride,
             const float *dots, int rows, int cols,
             const uint8_t *q, int h, int w, Peak *out, int max_count, float threshold) {
    if (w < 1 || h < 1 || h > 65535/w || threshold < .60 || max_count < 1) return -1;
    if (cols < 1 || rows < 1 || stride != cols + w) return -1;
    Scan scan;
    scan.first=(Peak){0,0,0};
    scan.size=0;
    scan.cutoff=0;
    scan.threshold=threshold;
    uint32_t tsum=0, tsq=0;
    for (int i=0;i<h*w;i++) {
        tsum+=q[i];
        tsq+=q[i]*q[i];
    }
    scan.n=h*w;
    scan.mean=(double)tsum/scan.n;
    scan.var=tsq-scan.mean*tsum;
    if (scan.var<.5) return -1;
    for (int y=0;y<rows;y++) {
        const uint32_t *stop=isum+y*stride,*sbot=stop+h*stride;
        const uint32_t *qtop=isq+y*stride,*qbot=qtop+h*stride;
        const float *row=dots+y*cols;
        int x=0;
#if defined(__aarch64__)
        // Screen four offsets at once against the best surviving value,
        // keeping 5% slack before exact evaluation. Include either polarity.
        const float32x4_t inv=vdupq_n_f32(1.f/scan.n);
        const float32x4_t average=vdupq_n_f32((float)scan.mean);
        float32x4_t cutoff=vdupq_n_f32(fminf(threshold,scan.first.score)*.95f);
        cutoff=vmulq_n_f32(vmulq_f32(cutoff,cutoff),scan.var);
        for (;x+3<cols;x+=4) {
            uint32x4_t a=vsubq_u32(vld1q_u32(sbot+x+w),vld1q_u32(stop+x+w));
            uint32x4_t b=vsubq_u32(vld1q_u32(sbot+x),vld1q_u32(stop+x));
            uint32x4_t c=vsubq_u32(vld1q_u32(qbot+x+w),vld1q_u32(qtop+x+w));
            uint32x4_t d=vsubq_u32(vld1q_u32(qbot+x),vld1q_u32(qtop+x));
            float32x4_t sum=vcvtq_f32_u32(vsubq_u32(a,b));
            float32x4_t sq=vcvtq_f32_u32(vsubq_u32(c,d));
            float32x4_t var=vfmsq_f32(sq,vmulq_f32(inv,sum),sum);
            float32x4_t dot=vfmsq_f32(vld1q_f32(row+x),sum,average);
            uint32x4_t ok=vandq_u32(vcgtq_f32(var,vdupq_n_f32(.499f)),
                vcgeq_f32(vmulq_f32(dot,dot),vmulq_f32(cutoff,var)));
            if (vmaxvq_u32(ok)) {
                for (int j=x;j<x+4;j++)
                    consider(&scan,j,y,row[j],rectangle(stop,sbot,j,w),rectangle(qtop,qbot,j,w));
            }
        }
#endif
        for (;x<cols;x++) consider(&scan,x,y,row[x],rectangle(stop,sbot,x,w),rectangle(qtop,qbot,x,w));
    }
    // Dense repeating patterns can fill the shortlist. In that case the
    // caller repeats the search with the standard OpenCV implementation.
    if (scan.size==4096) return -1;
    int used=1;
    out[0]=scan.first;
    // Match the Python nonmaximum suppression window around each winner.
    while (used<max_count && scan.first.score>=threshold) {
        Peak chosen={0,0,0};
        const Peak last=out[used-1];
        for (int i=0;i<scan.size;i++) {
            Peak *p=scan.list+i;
            if (abs(last.x-p->x)<=7 && abs(last.y-p->y)<=4) p->score=0;
            if (p->score>chosen.score) chosen=*p;
        }
        if (chosen.score<threshold) break;
        out[used++]=chosen;
    }
    return used;
}
