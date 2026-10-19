"""Pinned blank-English spaCy rule-based sentence segmentation with lossless spans."""
import spacy


def segment(blocks, configuration):
    if spacy.__version__ != configuration["spacy_version"]:
        raise RuntimeError(f"Expected spaCy {configuration['spacy_version']}; found {spacy.__version__}. No fallback is allowed.")
    nlp = spacy.blank("en")
    nlp.add_pipe("sentencizer", config=configuration["sentencizer"])
    result = []
    for block in blocks:
        if block["role"] != "Participant":
            continue
        text = block["full_text"]
        spans = list(nlp(text).sents)
        starts = [0] + [span.start_char for span in spans[1:]]
        for i, (start, end) in enumerate(zip(starts, starts[1:] + [len(text)]), 1):
            result.append({"transcript_id": block["transcript_id"], "block_id": block["block_id"],
                           "sentence_id": f"S{i:03d}", "sentence_sequence": i,
                           "sentence_text": text[start:end], "start_character": start, "end_character": end})
    return nlp, result
