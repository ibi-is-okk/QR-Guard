"""Character-level CNN and BiLSTM URL classifiers (offline comparison only).

This file is the single source of truth: notebooks/build_notebook.py embeds it
verbatim in the Colab notebook, and import_colab_results.py imports it to reload
the state_dicts trained there. Inputs are normalize_for_model(url) strings.
"""
import torch
from torch import nn
from torch.nn.utils.rnn import pack_padded_sequence, pad_packed_sequence

PAD, UNK = 0, 1


def build_vocab(texts, min_count=5):
    counts = {}
    for text in texts:
        for ch in text:
            counts[ch] = counts.get(ch, 0) + 1
    chars = sorted(ch for ch, n in counts.items() if n >= min_count)
    return {"<pad>": PAD, "<unk>": UNK, **{ch: i + 2 for i, ch in enumerate(chars)}}


def encode(texts, vocab, max_chars):
    """(N, max_chars) LongTensor; text truncated to its first max_chars characters."""
    out = torch.zeros((len(texts), max_chars), dtype=torch.long)
    for row, text in enumerate(texts):
        ids = [vocab.get(ch, UNK) for ch in text[:max_chars]] or [UNK]
        out[row, :len(ids)] = torch.tensor(ids, dtype=torch.long)
    return out


class CharCNN(nn.Module):
    def __init__(self, vocab_size, emb_dim=64, filters=256, kernel_sizes=(3, 5, 7), dropout=0.3):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim, padding_idx=PAD)
        self.convs = nn.ModuleList(nn.Conv1d(emb_dim, filters, k, padding=k // 2) for k in kernel_sizes)
        self.drop = nn.Dropout(dropout)
        self.fc = nn.Linear(filters * len(kernel_sizes), 1)

    def forward(self, x):  # x: (B, L) -> logits (B,)
        e = self.emb(x).transpose(1, 2)
        pooled = [torch.relu(conv(e)).amax(dim=2) for conv in self.convs]
        return self.fc(self.drop(torch.cat(pooled, dim=1))).squeeze(1)


class CharBiLSTM(nn.Module):
    def __init__(self, vocab_size, emb_dim=64, hidden=128, dropout=0.3):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim, padding_idx=PAD)
        self.lstm = nn.LSTM(emb_dim, hidden, batch_first=True, bidirectional=True)
        self.drop = nn.Dropout(dropout)
        self.fc = nn.Linear(4 * hidden, 1)

    def forward(self, x):  # x: (B, L) -> logits (B,)
        mask = x != PAD
        lengths = mask.sum(dim=1).clamp(min=1)
        packed = pack_padded_sequence(self.emb(x), lengths.cpu(), batch_first=True, enforce_sorted=False)
        out, _ = self.lstm(packed)
        out, _ = pad_packed_sequence(out, batch_first=True, total_length=x.size(1))
        m = mask.unsqueeze(-1).to(out.dtype)
        mean = (out * m).sum(dim=1) / lengths.unsqueeze(1).to(out.dtype)
        mx = out.masked_fill(m == 0, -1e4).amax(dim=1)
        return self.fc(self.drop(torch.cat([mean, mx], dim=1))).squeeze(1)


def build_model(kind, vocab_size, cfg):
    if kind == "cnn":
        return CharCNN(vocab_size, cfg["emb_dim"], cfg["filters"], tuple(cfg["kernel_sizes"]), cfg["dropout"])
    if kind == "bilstm":
        return CharBiLSTM(vocab_size, cfg["emb_dim"], cfg["hidden"], cfg["dropout"])
    raise ValueError(kind)
