// Minimal libav declarations so the foundation headers compile without FFmpeg headers.
// Only pointer/handle types and a few function names are needed for the class layouts.
#pragma once
#include <cstdint>
extern "C" {
struct AVFormatContext;
struct AVIOContext;
struct AVDictionary;
struct AVStream;
typedef struct AVRational { int num; int den; } AVRational;
void avformat_free_context(AVFormatContext*);
void avio_flush(AVIOContext*);
void av_freep(void*);
void avio_context_free(AVIOContext**);
void av_dict_free(AVDictionary**);
}
