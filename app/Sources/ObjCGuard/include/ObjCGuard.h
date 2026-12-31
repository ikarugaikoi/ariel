#import <Foundation/Foundation.h>

/// Runs the block and returns the reason if it raised an Objective-C exception, which Swift cannot catch.
/// AVFAudio raises one when the microphone's format changes between asking for it and using it.
FOUNDATION_EXPORT NSString *_Nullable MSCatchException(NS_NOESCAPE void (^_Nonnull block)(void));
