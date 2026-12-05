#ifndef ZUGUMI_PDF_METRICS_H
#define ZUGUMI_PDF_METRICS_H
#include <CoreGraphics/CoreGraphics.h>

typedef struct {
    double minimumTextPt;
    double minimumStrokePt;
    unsigned int shownTextOperations;
    unsigned int paintedStrokes;
    unsigned int unmeasuredOperations;
} ZugumiPDFMetrics;

/* Inspect the actual PDF graphics stream, following nested Form XObjects. */
ZugumiPDFMetrics ZugumiMeasurePDFPage(CGPDFPageRef page);
#endif
