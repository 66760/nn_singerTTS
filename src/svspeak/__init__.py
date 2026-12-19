"""svspeak -- small neural prosody model that exports speech-like Synthesizer V Studio 2 projects.

The package is organised as a compact pipeline:

    text -> frontend (syllables + SynthV phonemes)
         -> duration model -> frame prosody model (F0 / breathiness / loudness)
         -> Synthesizer V Studio 2 Pro .svp builder

Everything runs on CPU; CUDA is used automatically when available.
"""

__version__ = "0.1.0"
