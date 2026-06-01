# ================================================================
# Faust DelayVerb — standalone plugin-core project
# ================================================================

FAUST       ?= $(shell command -v faust 2>/dev/null || command -v /opt/homebrew/bin/faust 2>/dev/null || command -v /usr/local/bin/faust 2>/dev/null)
FAUST       := $(if $(FAUST),$(FAUST),faust)
ARCHDIR     := $(shell $(FAUST) --archdir)
ARCH_SF     := $(ARCHDIR)/sndfile.cpp

CXX         := clang++
CXXFLAGS    := -O3 -ffast-math -DFILE_MODE=2
INCLUDES    := -I/opt/homebrew/include -I/usr/local/include -I$(ARCHDIR)
LDFLAGS     := -L/opt/homebrew/lib -L/usr/local/lib -lsndfile

SRC_DIR     := src
BUILD_DIR   := build
DSP         := delay_reverb

.PHONY: all clean smoke json

all: $(BUILD_DIR)/$(DSP)

$(BUILD_DIR)/$(DSP): $(SRC_DIR)/$(DSP).dsp | $(BUILD_DIR)
	@echo "[faust] $< -> $@"
	$(FAUST) -lang cpp -a $(ARCH_SF) $< -o $(BUILD_DIR)/$(DSP).cpp
	$(CXX) $(CXXFLAGS) $(INCLUDES) $(BUILD_DIR)/$(DSP).cpp $(LDFLAGS) -o $@
	@echo "[ok]    $@"

json: | $(BUILD_DIR)
	$(FAUST) -json $(SRC_DIR)/$(DSP).dsp > $(BUILD_DIR)/$(DSP).json

smoke: $(BUILD_DIR)/$(DSP)
	./scripts/smoke_test.sh

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

clean:
	rm -rf $(BUILD_DIR)
