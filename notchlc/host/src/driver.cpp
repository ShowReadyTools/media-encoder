// nlc-host driver: drives the NotchLC Adobe plugin's embedded codec-foundation
// export session directly (no Adobe host involved).
//
// Loaded by nlc-host after the plugin bundle has been dlopen'd with RTLD_GLOBAL;
// all foundation / NotchLC symbols resolve against the plugin at load time
// (this dylib is linked with -undefined dynamic_lookup).
//
// Frames arrive on stdin as raw packed pixels (BGRA or ARGB, 8 or 16 bit),
// exactly width*height*bytesPerPixel bytes each, top-left or bottom-left origin.

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <map>
#include <memory>
#include <new>
#include <string>
#include <vector>

#include "exporter.hpp"   // pulls in movie_writer.hpp, codec_registration.hpp, freelist.hpp

namespace {

struct Args {
    std::string out;
    int width = 0, height = 0;
    int64_t fpsNum = 25, fpsDen = 1;
    int frames = 0;             // expected frame count (for moov size guess); 0 = unknown
    int quality = INT32_MIN;    // INT32_MIN = codec default
    int alpha = 0;
    std::string layout = "bgra";   // bgra | argb
    std::string origin = "bottom"; // bottom | top
    std::string bits = "8";        // 8 | 16 | 16_32k
    std::string audioRaw;          // path to s16le interleaved PCM
    int audioChannels = 0, audioRate = 0;
    int moovEarly = 0;
    bool info = false;
    bool selftest = false;
    bool verbose = false;
};

[[noreturn]] void usage(const char* msg = nullptr) {
    if (msg) fprintf(stderr, "error: %s\n", msg);
    fprintf(stderr,
        "usage: nlc-host [--plugin PATH] --out FILE --width W --height H [--fps N/D] [--frames N]\n"
        "                [--quality Q] [--alpha 0|1] [--layout bgra|argb] [--origin bottom|top]\n"
        "                [--bits 8|16|16_32k] [--audio-raw FILE --audio-channels C --audio-rate R]\n"
        "                [--moov-early 0|1] [--verbose]     < raw frames on stdin\n"
        "       nlc-host [--plugin PATH] --info\n"
        "       nlc-host [--plugin PATH] --selftest [--width W --height H --alpha 0|1 --quality Q] [--out test.mov]\n");
    exit(2);
}

Args parse(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        std::string k = argv[i];
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) usage((std::string("missing value for ") + name).c_str());
            return argv[++i];
        };
        if (k == "--plugin") { need("--plugin"); }   // consumed by host.cpp, skip value
        else if (k == "--out") a.out = need("--out");
        else if (k == "--width") a.width = atoi(need("--width").c_str());
        else if (k == "--height") a.height = atoi(need("--height").c_str());
        else if (k == "--fps") {
            std::string v = need("--fps");
            auto slash = v.find('/');
            if (slash == std::string::npos) { a.fpsNum = atoll(v.c_str()); a.fpsDen = 1; }
            else { a.fpsNum = atoll(v.substr(0, slash).c_str()); a.fpsDen = atoll(v.substr(slash + 1).c_str()); }
        }
        else if (k == "--frames") a.frames = atoi(need("--frames").c_str());
        else if (k == "--quality") a.quality = atoi(need("--quality").c_str());
        else if (k == "--alpha") a.alpha = atoi(need("--alpha").c_str());
        else if (k == "--layout") a.layout = need("--layout");
        else if (k == "--origin") a.origin = need("--origin");
        else if (k == "--bits") a.bits = need("--bits");
        else if (k == "--audio-raw") a.audioRaw = need("--audio-raw");
        else if (k == "--audio-channels") a.audioChannels = atoi(need("--audio-channels").c_str());
        else if (k == "--audio-rate") a.audioRate = atoi(need("--audio-rate").c_str());
        else if (k == "--moov-early") a.moovEarly = atoi(need("--moov-early").c_str());
        else if (k == "--info") a.info = true;
        else if (k == "--selftest") a.selftest = true;
        else if (k == "--verbose" || k == "-v") a.verbose = true;
        else if (k == "-h" || k == "--help") usage();
        else usage((std::string("unknown argument ") + k).c_str());
    }
    return a;
}

std::string fourcc(const std::array<char, 4>& c) { return std::string(c.data(), 4); }

void printInfo() {
    const CodecDetails& d = CodecRegistry::details();
    printf("productName:          %s\n", d.productName.c_str());
    printf("fileFormatName:       %s (%s) ext=%s  fileFormat=%s\n", d.fileFormatName.c_str(),
           d.fileFormatShortName.c_str(), d.videoFileExt.c_str(), fourcc(d.fileFormat).c_str());
    printf("videoFormat (4CC):    %s\n", fourcc(d.videoFormat).c_str());
    printf("subtypes:             %zu\n", d.subtypes.size());
    for (auto& s : d.subtypes) printf("   %s  %s\n", fourcc(s.first).c_str(), s.second.c_str());
    printf("defaultSubType:       %s\n", fourcc(d.defaultSubType).c_str());
    printf("isHighBitDepth:       %d\n", (int)d.isHighBitDepth);
    printf("hasExplicitAlpha:     %d\n", (int)d.hasExplicitIncludeAlphaChannel);
    printf("hasChunkCount:        %d\n", (int)d.hasChunkCount);
    printf("quality.hasQuality:   %d  default=%d\n", (int)d.quality.hasQualityForAnySubType, d.quality.defaultQuality);
    for (auto& q : d.quality.descriptions) printf("   quality %d = %s\n", q.first, q.second.c_str());
    printf("logName:              %s\n", CodecRegistry::logName().c_str());
    printf("pixelFormatSize(noalpha,default q): %.3f bytes/pixel\n",
           CodecRegistry::getPixelFormatSize(withoutAlpha, d.videoFormat, d.quality.defaultQuality));
    printf("pixelFormatSize(alpha,default q):   %.3f bytes/pixel\n",
           CodecRegistry::getPixelFormatSize(withAlpha, d.videoFormat, d.quality.defaultQuality));
}

// Output file plumbing for MovieWriter (same contract as foundation's createMovieFile).
struct OutFile {
    FILE* fp = nullptr;
    std::string path;
};

MovieFile makeMovieFile(std::shared_ptr<OutFile> f) {
    MovieFile m;
    m.onOpenForWrite = [f]() {
        f->fp = fopen(f->path.c_str(), "wb");
        if (!f->fp) throw std::runtime_error("cannot open output file: " + f->path + " (" + strerror(errno) + ")");
    };
    m.onWrite = [f](const uint8_t* data, int size) -> size_t {
        if (!f->fp) return (size_t)-1;
        return fwrite(data, 1, (size_t)size, f->fp) == (size_t)size ? 0 : (size_t)-1;
    };
    m.onSeek = [f](int64_t offset, int whence) -> int {
        if (!f->fp) return -1;
        return fseeko(f->fp, (off_t)offset, whence) == 0 ? 0 : -1;
    };
    m.onClose = [f]() -> int {
        if (!f->fp) return 0;
        int rc = fclose(f->fp);
        f->fp = nullptr;
        return rc == 0 ? 0 : -1;
    };
    return m;
}

// Allocate with slack: if the plugin's fork of the foundation grew a class by a few members,
// a header-vs-binary size mismatch must not scribble past the allocation.
template <class T, class... A>
T* newWithSlack(A&&... args) {
    void* mem = ::operator new(sizeof(T) + 16384);
    memset(mem, 0, sizeof(T) + 16384);
    return new (mem) T(std::forward<A>(args)...);
}

size_t readFully(FILE* in, uint8_t* buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        size_t r = fread(buf + got, 1, n - got, in);
        if (r == 0) break;
        got += r;
    }
    return got;
}

} // namespace

// Direct, single-threaded exercise of the codec job API: tells us exactly which input
// formats the encoder accepts and surfaces exception text that the Exporter's worker
// threads would otherwise swallow.
static int selfTest(const Args& a) {
    const CodecDetails& d = CodecRegistry::details();
    int w = a.width > 0 ? a.width : 256, h = a.height > 0 ? a.height : 144;
    int quality = a.quality == INT32_MIN ? d.quality.defaultQuality : a.quality;
    CodecAlpha alpha = a.alpha ? withAlpha : withoutAlpha;
    printf("selftest %dx%d quality %d alpha %d\n", w, h, quality, (int)alpha);

    struct Variant { const char* name; uint32_t fmt; size_t bpp; };
    Variant variants[] = {
        {"BGRA bottom U8",      ChannelFormat_U8      | ChannelLayout_BGRA | FrameOrigin_BottomLeft, 4},
        {"BGRA top    U8",      ChannelFormat_U8      | ChannelLayout_BGRA | FrameOrigin_TopLeft,    4},
        {"ARGB top    U8",      ChannelFormat_U8      | ChannelLayout_ARGB | FrameOrigin_TopLeft,    4},
        {"BGRA bottom U16_32k", ChannelFormat_U16_32k | ChannelLayout_BGRA | FrameOrigin_BottomLeft, 8},
        {"BGRA top    U16_32k", ChannelFormat_U16_32k | ChannelLayout_BGRA | FrameOrigin_TopLeft,    8},
        {"ARGB top    U16_32k", ChannelFormat_U16_32k | ChannelLayout_ARGB | FrameOrigin_TopLeft,    8},
        {"BGRA top    U16",     ChannelFormat_U16     | ChannelLayout_BGRA | FrameOrigin_TopLeft,    8},
        {"BGRA top    F32",     ChannelFormat_F32     | ChannelLayout_BGRA | FrameOrigin_TopLeft,   16},
    };
    std::vector<uint8_t> encodedFirst;
    // quality scan: which raw quality values does the encoder job accept?
    {
        int cands[] = {0,1,2,3,4,5,6,7,8,9,10,20,50,100,200,204,205,300,400,407,408,500,600,611,612,700,800,815,816,900,999,1000};
        printf("  quality scan (BGRA bottom U8): ");
        for (int q : cands) {
            try {
                std::unique_ptr<EncoderParametersBase> params = std::make_unique<EncoderParametersBase>(
                    FrameSize{w, h}, alpha, d.videoFormat, HapChunkCounts{1, 1, 1, 1}, q);
                UniqueEncoder encoder = CodecRegistry::codec()->createEncoder(std::move(params));
                std::unique_ptr<EncoderJob> job = encoder->create();
                std::vector<uint8_t> frame((size_t)w * 4 * h, 128);
                job->copyExternalToLocal(frame.data(), (size_t)w * 4, ChannelFormat_U8 | ChannelLayout_BGRA | FrameOrigin_BottomLeft);
                EncodeOutput out; job->encode(out);
                printf("%d:OK(%zu) ", q, out.buffer.size());
            } catch (const std::exception& e) { printf("%d:%s ", q, e.what()); }
            fflush(stdout);
        }
        printf("\n");
    }
    for (auto& v : variants) {
        printf("  %-22s ", v.name); fflush(stdout);
        try {
            std::unique_ptr<EncoderParametersBase> params = std::make_unique<EncoderParametersBase>(
                FrameSize{w, h}, alpha, d.videoFormat, HapChunkCounts{1, 1, 1, 1}, quality);
            UniqueEncoder encoder = CodecRegistry::codec()->createEncoder(std::move(params));
            if (!encoder) { printf("createEncoder -> null\n"); continue; }
            std::unique_ptr<EncoderJob> job = encoder->create();
            if (!job) { printf("create job -> null\n"); continue; }
            size_t stride = (size_t)w * v.bpp;
            std::vector<uint8_t> frame(stride * h);
            // simple gradient so the encoder has real content
            for (int y = 0; y < h; ++y)
                for (int x = 0; x < w; ++x) {
                    uint8_t* p = &frame[y * stride + x * v.bpp];
                    if (v.bpp == 4) { p[0] = (uint8_t)x; p[1] = (uint8_t)y; p[2] = (uint8_t)(x ^ y); p[3] = 255; }
                    else if (v.bpp == 8) { uint16_t* q = (uint16_t*)p; uint16_t m = (v.fmt & ChannelFormatMask) == ChannelFormat_U16_32k ? 32768 : 65535;
                        q[0] = (uint16_t)((uint32_t)x * m / w); q[1] = (uint16_t)((uint32_t)y * m / h); q[2] = (uint16_t)((x ^ y) * 97 % m); q[3] = m; }
                    else { float* f = (float*)p; f[0] = (float)x / w; f[1] = (float)y / h; f[2] = 0.5f; f[3] = 1.0f; }
                }
            auto t0 = std::chrono::steady_clock::now();
            job->copyExternalToLocal(frame.data(), stride, v.fmt);
            EncodeOutput out;
            job->encode(out);
            double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
            printf("OK  -> %zu bytes in %.1f ms\n", out.buffer.size(), ms);
            if (encodedFirst.empty()) encodedFirst = out.buffer;
        } catch (const std::exception& e) {
            printf("EXCEPTION: %s\n", e.what());
        } catch (...) {
            printf("EXCEPTION (non-std)\n");
        }
    }
    if (encodedFirst.empty() || a.out.empty()) return 0;

    // write a 3-frame movie with MovieWriter directly (no Exporter threads)
    printf("writing %s via MovieWriter directly... ", a.out.c_str()); fflush(stdout);
    try {
        auto outFile = std::make_shared<OutFile>();
        outFile->path = a.out;
        MovieFile movieFile = makeMovieFile(outFile);
        MovieErrorCallback onError = [](const char* msg) { fprintf(stderr, "writer error: %s\n", msg); };
        movieFile.onOpenForWrite();
        std::unique_ptr<EncoderParametersBase> params = std::make_unique<EncoderParametersBase>(
            FrameSize{w, h}, alpha, d.videoFormat, HapChunkCounts{1, 1, 1, 1}, quality);
        UniqueEncoder encoder = CodecRegistry::codec()->createEncoder(std::move(params));
        MovieWriter* writer = newWithSlack<MovieWriter>(d.videoFormat, d.fileFormatShortName, w, h,
            encoder->encodedBitDepth(), Rational{25, 1}, 3, (int32_t)0, movieFile, onError, false);
        writer->writeHeader();
        for (int i = 0; i < 3; ++i) writer->writeVideoFrame(encodedFirst.data(), encodedFirst.size());
        writer->flush();
        writer->writeTrailer();
        writer->close();
        delete writer;
        printf("OK\n");
    } catch (const std::exception& e) {
        printf("EXCEPTION: %s\n", e.what());
    }
    return 0;
}

extern "C" int nlc_run(int argc, char** argv) {
    Args a = parse(argc, argv);
    if (a.info) { printInfo(); return 0; }
    if (a.selftest) return selfTest(a);
    if (a.out.empty() || a.width <= 0 || a.height <= 0) usage("--out, --width and --height are required");

    const CodecDetails& d = CodecRegistry::details();

    // ---- quality ----
    int quality = a.quality;
    if (quality == INT32_MIN) quality = d.quality.defaultQuality;
    if (d.quality.hasQualityForAnySubType && !d.quality.descriptions.empty()
        && d.quality.descriptions.find(quality) == d.quality.descriptions.end()) {
        fprintf(stderr, "error: quality %d not offered by codec; valid values:\n", quality);
        for (auto& q : d.quality.descriptions) fprintf(stderr, "   %d = %s\n", q.first, q.second.c_str());
        return 2;
    }

    // ---- frame format ----
    uint32_t fmt = 0;
    size_t bpp = 4;
    bool scaleTo32k = false;
    if (a.bits == "8") fmt |= ChannelFormat_U8;
    else if (a.bits == "16") { fmt |= ChannelFormat_U16; bpp = 8; }
    else if (a.bits == "16_32k") { fmt |= ChannelFormat_U16_32k; bpp = 8; scaleTo32k = true; }
    else usage("--bits must be 8, 16 or 16_32k");
    if (a.layout == "bgra") fmt |= ChannelLayout_BGRA;
    else if (a.layout == "argb") fmt |= ChannelLayout_ARGB;
    else usage("--layout must be bgra or argb");
    if (a.origin == "bottom") fmt |= FrameOrigin_BottomLeft;
    else if (a.origin == "top") fmt |= FrameOrigin_TopLeft;
    else usage("--origin must be bottom or top");

    const size_t stride = (size_t)a.width * bpp;
    const size_t frameBytes = stride * (size_t)a.height;

    CodecAlpha alpha = a.alpha ? withAlpha : withoutAlpha;
    FrameSize frameSize{a.width, a.height};
    Rational frameRate = SimplifyAndSnapToMpegFrameRate(Rational{a.fpsNum, a.fpsDen});
    if (frameRate.numerator != a.fpsNum || frameRate.denominator != a.fpsDen)
        fprintf(stderr, "note: frame rate snapped %lld/%lld -> %lld/%lld\n",
                (long long)a.fpsNum, (long long)a.fpsDen, (long long)frameRate.numerator, (long long)frameRate.denominator);

    bool withAudio = !a.audioRaw.empty();
    if (withAudio && (a.audioChannels <= 0 || a.audioRate <= 0)) usage("--audio-raw needs --audio-channels and --audio-rate");

    fprintf(stderr, "nlc-host: %dx%d %lld/%lld fps, quality %d (%s), alpha %d, input %s/%s/%s, frames %d, audio %s\n",
            a.width, a.height, (long long)frameRate.numerator, (long long)frameRate.denominator, quality,
            d.quality.descriptions.count(quality) ? d.quality.descriptions.at(quality).c_str() : "?",
            (int)alpha, a.layout.c_str(), a.origin.c_str(), a.bits.c_str(), a.frames,
            withAudio ? "yes" : "no");
    fprintf(stderr, "nlc-host: codec %s via %s\n", d.productName.c_str(), CodecRegistry::logName().c_str());

    auto t0 = std::chrono::steady_clock::now();
    try {
        // ---- encoder ----
        std::unique_ptr<EncoderParametersBase> params = std::make_unique<EncoderParametersBase>(
            frameSize, alpha, d.videoFormat, HapChunkCounts{1, 1, 1, 1}, quality);
        UniqueEncoder encoder = CodecRegistry::codec()->createEncoder(std::move(params));
        if (!encoder) throw std::runtime_error("createEncoder returned null");

        // ---- movie file / writer ----
        auto outFile = std::make_shared<OutFile>();
        outFile->path = a.out;
        MovieFile movieFile = makeMovieFile(outFile);
        MovieErrorCallback onError = [](const char* msg) { fprintf(stderr, "nlc-host: writer error: %s\n", msg); };

        movieFile.onOpenForWrite();

        int32_t maxFrames = a.frames > 0 ? a.frames : 1;
        MovieWriter* writer = newWithSlack<MovieWriter>(
            d.videoFormat, d.fileFormatShortName,
            a.width, a.height,
            encoder->encodedBitDepth(),
            frameRate,
            maxFrames, (int32_t)0,
            movieFile, onError,
            a.moovEarly != 0);
        if (withAudio)
            writer->addAudioStream(a.audioChannels, a.audioRate, 2, AudioEncoding_Signed_PCM);
        writer->writeHeader();

        // ---- export session ----
        Exporter* exporter = newWithSlack<Exporter>(std::move(encoder), std::unique_ptr<MovieWriter>(writer));
        struct ExporterGuard {
            Exporter* e;
            ~ExporterGuard() { if (e) { e->~Exporter(); ::operator delete((void*)e); } }
        } guard{exporter};

        // ---- audio preload (Premiere-style: all audio before video, 1024-sample packets) ----
        if (withAudio) {
            FILE* af = fopen(a.audioRaw.c_str(), "rb");
            if (!af) throw std::runtime_error("cannot open audio file " + a.audioRaw);
            const int samplesPerPacket = 1024;
            const size_t bytesPerSampleFrame = (size_t)a.audioChannels * 2;
            std::vector<uint8_t> abuf(samplesPerPacket * bytesPerSampleFrame);
            int64_t pts = 0;
            size_t total = 0;
            while (true) {
                size_t got = readFully(af, abuf.data(), abuf.size());
                if (got == 0) break;
                size_t frames = got / bytesPerSampleFrame;
                // (Exporter::writeAudioFrame is not exported by the plugin build; dispatchAudio
                //  goes through the job queue and is written in dispatch order, ahead of video)
                exporter->dispatchAudio(pts, abuf.data(), frames * bytesPerSampleFrame);
                pts += (int64_t)frames;
                total += frames;
                if (got < abuf.size()) break;
            }
            fclose(af);
            fprintf(stderr, "nlc-host: audio %zu samples written\n", total);
        }

        // ---- video loop ----
        std::vector<uint8_t> frame(frameBytes);
        int64_t i = 0;
        FILE* in = stdin;
        while (true) {
            size_t got = readFully(in, frame.data(), frameBytes);
            if (got == 0) break;
            if (got != frameBytes) {
                fprintf(stderr, "nlc-host: warning: short final frame (%zu of %zu bytes) ignored\n", got, frameBytes);
                break;
            }
            if (scaleTo32k) {
                uint16_t* p = reinterpret_cast<uint16_t*>(frame.data());
                size_t n = frameBytes / 2;
                for (size_t k = 0; k < n; ++k) p[k] = (uint16_t)((p[k] + 1u) >> 1);
            }
            exporter->dispatchVideo(i, frame.data(), stride, fmt);
            ++i;
            if (a.frames > 0 ? (i % 10 == 0 || i == a.frames) : (i % 10 == 0))
                fprintf(stderr, "frame=%lld/%d\n", (long long)i, a.frames);
        }
        fprintf(stderr, "nlc-host: %lld frames dispatched, finishing...\n", (long long)i);
        exporter->close();
        guard.e = nullptr;
        exporter->~Exporter();
        ::operator delete((void*)exporter);

        double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        fprintf(stderr, "nlc-host: done %lld frames in %.1fs (%.1f fps)\n", (long long)i, secs, secs > 0 ? i / secs : 0.0);
        return 0;
    }
    catch (const MovieWriterInvalidData&) {
        fprintf(stderr, "nlc-host: moov size guess too small (re-run with --moov-early 0)\n");
        return 3;
    }
    catch (const std::exception& e) {
        fprintf(stderr, "nlc-host: FAILED: %s\n", e.what());
        return 1;
    }
}
