/* Only Quartz is needed at runtime. Text sizes and line widths are obtained
 * from painted PDF instructions, after the page and form transformations. */
#include "PDFMetrics.h"
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    CGAffineTransform ctm;
    CGAffineTransform textMatrix;
    double fontSize;
    double strokeWidth;
    int textMode;
} GraphicsState;

typedef struct {
    GraphicsState state;
    GraphicsState saved[64];
    size_t savedCount;
    size_t depth;
    CGPDFContentStreamRef stream;
    CGPDFOperatorTableRef operators;
    ZugumiPDFMetrics *metrics;
} Scan;

static void unresolved(Scan *scan) { scan->metrics->unmeasuredOperations++; }

/* Column-vector semantics: apply inside first and outside second. */
static CGAffineTransform combine(CGAffineTransform outside, CGAffineTransform inside) {
    return CGAffineTransformConcat(inside, outside);
}

static bool popMatrix(CGPDFScannerRef scanner, CGAffineTransform *matrix) {
    CGPDFReal n[6];
    for (int i = 5; i >= 0; i--) if (!CGPDFScannerPopNumber(scanner, &n[i])) return false;
    *matrix = CGAffineTransformMake(n[0], n[1], n[2], n[3], n[4], n[5]);
    return true;
}

static void save(CGPDFScannerRef scanner, void *context) {
    (void)scanner;
    Scan *s = context;
    if (s->savedCount >= 64) { unresolved(s); return; }
    s->saved[s->savedCount++] = s->state;
}

static void restore(CGPDFScannerRef scanner, void *context) {
    (void)scanner;
    Scan *s = context;
    if (!s->savedCount) { unresolved(s); return; }
    /* Text position matrices belong to the text object, outside q/Q. */
    CGAffineTransform textPosition = s->state.textMatrix;
    s->state = s->saved[--s->savedCount];
    s->state.textMatrix = textPosition;
}

static void matrix(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGAffineTransform m;
    if (popMatrix(scanner, &m)) s->state.ctm = combine(s->state.ctm, m);
    else unresolved(s);
}

static void lineWidth(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGPDFReal w;
    if (CGPDFScannerPopNumber(scanner, &w)) s->state.strokeWidth = w;
    else unresolved(s);
}

static void stroke(CGPDFScannerRef scanner, void *context) {
    (void)scanner;
    Scan *s = context;
    CGAffineTransform m = s->state.ctm;
    /* Direction-independent lower bound under non-uniform scaling or shear.
     * sigma_min = |det|/sigma_max avoids cancellation for slender matrices. */
    double sum = m.a*m.a + m.b*m.b + m.c*m.c + m.d*m.d;
    double det = m.a*m.d - m.b*m.c;
    double largest = sqrt((sum + sqrt(fmax(0, sum*sum - 4*det*det))) / 2);
    double w = largest > 0 ? fabs(det) / largest * s->state.strokeWidth : 0;
    if (!isfinite(w) || w < 0) { unresolved(s); return; }
    s->metrics->minimumStrokePt = fmin(s->metrics->minimumStrokePt, w);
    s->metrics->paintedStrokes++;
}

static void beginText(CGPDFScannerRef scanner, void *context) {
    (void)scanner;
    ((Scan *)context)->state.textMatrix = CGAffineTransformIdentity;
}

static void textMatrix(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    if (!popMatrix(scanner, &s->state.textMatrix)) unresolved(s);
}

static void font(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGPDFReal size;
    const char *name = NULL;
    if (!CGPDFScannerPopNumber(scanner, &size) || !CGPDFScannerPopName(scanner, &name)) {
        unresolved(s);
        return;
    }
    s->state.fontSize = size;
}

static void textMode(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGPDFInteger mode;
    if (CGPDFScannerPopInteger(scanner, &mode) && mode >= 0 && mode <= 7) s->state.textMode = (int)mode;
    else unresolved(s);
}

static void measureText(Scan *s) {
    /* Modes 3 and 7 draw no text. Text rise, horizontal spacing and line
     * moves affect location or width, not the height of one em. */
    if (s->state.textMode == 3 || s->state.textMode == 7) return;
    CGAffineTransform m = combine(s->state.ctm, s->state.textMatrix);
    double height = fabs(s->state.fontSize) * hypot(m.c, m.d);
    if (!(height > 0) || !isfinite(height)) { unresolved(s); return; }
    s->metrics->minimumTextPt = fmin(s->metrics->minimumTextPt, height);
    s->metrics->shownTextOperations++;
}

static void stringText(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGPDFStringRef value = NULL;
    if (!CGPDFScannerPopString(scanner, &value)) { unresolved(s); return; }
    if (CGPDFStringGetLength(value)) measureText(s);
}

static void arrayText(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    CGPDFArrayRef array = NULL;
    if (!CGPDFScannerPopArray(scanner, &array)) { unresolved(s); return; }
    for (size_t i = 0; i < CGPDFArrayGetCount(array); i++) {
        CGPDFStringRef value = NULL;
        if (CGPDFArrayGetString(array, i, &value) && CGPDFStringGetLength(value)) {
            measureText(s);
            break;
        }
    }
}

static void extState(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    const char *name = NULL;
    CGPDFDictionaryRef dict = NULL;
    if (!CGPDFScannerPopName(scanner, &name)) { unresolved(s); return; }
    CGPDFObjectRef obj = CGPDFContentStreamGetResource(s->stream, "ExtGState", name);
    if (!obj || !CGPDFObjectGetValue(obj, kCGPDFObjectTypeDictionary, &dict)) { unresolved(s); return; }
    CGPDFReal width;
    if (CGPDFDictionaryGetNumber(dict, "LW", &width)) s->state.strokeWidth = width;
    CGPDFArrayRef fontArray;
    if (CGPDFDictionaryGetArray(dict, "Font", &fontArray)) {
        CGPDFReal size;
        if (!CGPDFArrayGetNumber(fontArray, 1, &size)) { unresolved(s); return; }
        s->state.fontSize = size;
    }
}

static void readStream(Scan *s) {
    CGPDFScannerRef scanner = CGPDFScannerCreate(s->stream, s->operators, s);
    if (!scanner) { unresolved(s); return; }
    if (!CGPDFScannerScan(scanner) || s->savedCount != 0) unresolved(s);
    CGPDFScannerRelease(scanner);
}

static void xObject(CGPDFScannerRef scanner, void *context) {
    Scan *s = context;
    const char *name = NULL;
    CGPDFStreamRef stream = NULL;
    if (!CGPDFScannerPopName(scanner, &name)) { unresolved(s); return; }
    CGPDFObjectRef obj = CGPDFContentStreamGetResource(s->stream, "XObject", name);
    if (!obj || !CGPDFObjectGetValue(obj, kCGPDFObjectTypeStream, &stream)) { unresolved(s); return; }
    CGPDFDictionaryRef dict = CGPDFStreamGetDictionary(stream);
    const char *subtype = NULL;
    if (!CGPDFDictionaryGetName(dict, "Subtype", &subtype)) { unresolved(s); return; }
    /* These fixtures contain vector graphics and searchable labels. Any
     * raster XObject means ink could evade the nominal-width check. */
    if (strcmp(subtype, "Form") != 0 || s->depth >= 16) { unresolved(s); return; }
    CGPDFDictionaryRef resources = NULL;
    CGPDFDictionaryGetDictionary(dict, "Resources", &resources);
    CGPDFContentStreamRef form = CGPDFContentStreamCreateWithStream(stream, resources, s->stream);
    if (!form) { unresolved(s); return; }
    Scan child = {.state=s->state, .depth=s->depth + 1, .stream=form, .operators=s->operators, .metrics=s->metrics};
    CGPDFArrayRef array;
    if (CGPDFDictionaryGetArray(dict, "Matrix", &array)) {
        CGPDFReal n[6];
        for (size_t i = 0; i < 6; i++) {
            if (!CGPDFArrayGetNumber(array, i, &n[i])) {
                CGPDFContentStreamRelease(form);
                unresolved(s);
                return;
            }
        }
        child.state.ctm = combine(s->state.ctm, CGAffineTransformMake(n[0], n[1], n[2], n[3], n[4], n[5]));
    }
    readStream(&child);
    CGPDFContentStreamRelease(form);
}

static void unsupported(CGPDFScannerRef scanner, void *context) {
    (void)scanner;
    unresolved(context);
}

ZugumiPDFMetrics ZugumiMeasurePDFPage(CGPDFPageRef page) {
    ZugumiPDFMetrics metrics = {.minimumTextPt=INFINITY, .minimumStrokePt=INFINITY};
    CGPDFOperatorTableRef table = CGPDFOperatorTableCreate();
    CGPDFContentStreamRef stream = page ? CGPDFContentStreamCreateWithPage(page) : NULL;
    if (table && stream) {
        struct { const char *operator; CGPDFOperatorCallback callback; } ops[] = {
            {"q",save}, {"Q",restore}, {"cm",matrix}, {"w",lineWidth}, {"gs",extState},
            {"S",stroke}, {"s",stroke}, {"B",stroke}, {"B*",stroke}, {"b",stroke}, {"b*",stroke},
            {"BT",beginText}, {"Tm",textMatrix}, {"Tf",font}, {"Tr",textMode},
            {"Tj",stringText}, {"'",stringText}, {"\"",stringText}, {"TJ",arrayText}, {"Do",xObject},
            {"BI",unsupported}, {"EI",unsupported}, {"sh",unsupported},
        };
        for (size_t i = 0; i < sizeof(ops)/sizeof(ops[0]); i++) {
            CGPDFOperatorTableSetCallback(table, ops[i].operator, ops[i].callback);
        }
        Scan s = {.stream=stream, .operators=table, .metrics=&metrics,
                  .state={.ctm=CGAffineTransformIdentity, .textMatrix=CGAffineTransformIdentity, .strokeWidth=1}};
        CGPDFReal unit = 1;
        CGPDFDictionaryRef pageDictionary = CGPDFPageGetDictionary(page);
        if (pageDictionary && CGPDFDictionaryGetNumber(pageDictionary, "UserUnit", &unit)) {
            if (!(unit > 0) || !isfinite(unit)) unresolved(&s);
            else s.state.ctm = CGAffineTransformMakeScale(unit, unit);
        }
        readStream(&s);
    } else metrics.unmeasuredOperations++;
    if (stream) CGPDFContentStreamRelease(stream);
    if (table) CGPDFOperatorTableRelease(table);
    if (!isfinite(metrics.minimumTextPt)) metrics.minimumTextPt = 0;
    if (!isfinite(metrics.minimumStrokePt)) metrics.minimumStrokePt = 0;
    return metrics;
}
