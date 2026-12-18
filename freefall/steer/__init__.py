"""The parts of the Steerer, one job each. freefall.py builds the Steerer from these mixins and keeps the router
(Steerer.handle) and the main loop. Each part reads the shared helpers and settings through `ff` (the freefall
module) at call time, so a test that swaps freefall.load_settings is seen everywhere."""
