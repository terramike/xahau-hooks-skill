#!/usr/bin/env node
// install-testnet.js — install ONE compiled hook on Xahau TESTNET.
//
// HARD SAFETY RULE, enforced in code below BEFORE anything else runs
// (before the xahau library is even loaded, before any key file is
// read, before any network call): this tool refuses every network
// except Xahau testnet. There is no flag, environment variable, or
// config that changes this. Mainnet installs are not a feature of
// this skill — if you want a hook on a mainnet account, use Xaman
// and a SetHook you have reviewed yourself, outside this tool.
//
// Usage:
//   node tools/install-testnet.js \
//     --wasm hook.wasm \
//     --key-file testnet-keys.json \
//     --namespace-string "my-hook" \
//     --on Payment,Invoke \
//     [--collect] [--network xahau-testnet] [--fee 2000000]
//
// Key file: JSON {"seed": "s..."} or text containing SEED=s... or a
// bare seed on its own line. TESTNET KEYS ONLY — a testnet seed is
// worthless on mainnet, which is exactly why this tool can exist.
'use strict';

// ---- argument parse + network guard (no imports above this line) ----
function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--collect') out.collect = true;
    else if (a.startsWith('--')) out[a.slice(2)] = argv[++i];
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
const NETWORK = args.network || 'xahau-testnet';
const TESTNET_RPC = 'https://xahau-test.net';
const TESTNET_NETWORK_ID = 21338;

if (NETWORK !== 'xahau-testnet') {
  console.error(`REFUSED: network "${NETWORK}" is not xahau-testnet. ` +
    'This tool installs hooks on Xahau TESTNET only (NetworkID 21338). ' +
    'Mainnet installs are never performed by this skill.');
  process.exit(3);
}
if (args.rpc && args.rpc !== TESTNET_RPC) {
  console.error(`REFUSED: RPC endpoint "${args.rpc}" is not the Xahau ` +
    `testnet node (${TESTNET_RPC}).`);
  process.exit(3);
}

// ---- only now is it safe to load libraries and touch keys/network ----
const fs = require('fs');
const crypto = require('crypto');
const { Wallet } = require('xahau');

const NAME_TO_TT = {
  Payment: 0, EscrowCreate: 1, EscrowFinish: 2, AccountSet: 3,
  EscrowCancel: 4, SetRegularKey: 5, OfferCreate: 7, OfferCancel: 8,
  TicketCreate: 10, SignerListSet: 12, PaymentChannelCreate: 13,
  PaymentChannelFund: 14, PaymentChannelClaim: 15, CheckCreate: 16,
  CheckCash: 17, CheckCancel: 18, DepositPreauth: 19, TrustSet: 20,
  AccountDelete: 21, SetHook: 22, NFTokenMint: 25, NFTokenBurn: 26,
  ClaimReward: 98, Cron: 92, CronSet: 93, Remit: 95,
  GenesisMint: 96, Import: 97, Invoke: 99, SetRemarks: 94,
  SetManifest: 91, URITokenMint: 45, URITokenBurn: 46, URITokenBuy: 47,
};

// HookOn, computed from the documented bit rule — never hand-typed:
// 256-bit active-low (bit set = do NOT fire), except bit 22 (SetHook)
// which is active-high.
function computeHookOn(fireTts) {
  let v = (1n << 256n) - 1n;
  for (let tt = 0; tt < 256; tt++) {
    if (tt === 22) {
      if (fireTts.includes(22)) v |= 1n << 22n; else v &= ~(1n << 22n);
    } else if (fireTts.includes(tt)) {
      v &= ~(1n << BigInt(tt));
    }
  }
  return v.toString(16).toUpperCase().padStart(64, '0');
}

function readSeed(keyFile) {
  const raw = fs.readFileSync(keyFile, 'utf8');
  try {
    const j = JSON.parse(raw);
    if (j.seed) return j.seed;
    if (j.secret) return j.secret;
  } catch (e) { /* not JSON — fall through to text formats */ }
  const m = raw.match(/SEED\s*=\s*(\S+)/) || raw.match(/^\s*(s[0-9a-zA-Z]{20,})\s*$/m);
  if (m) return m[1].trim();
  throw new Error('no seed found in key file (want {"seed": ...}, SEED=..., or a bare seed line)');
}

async function rpc(method, params) {
  const res = await fetch(TESTNET_RPC, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0',
    },
    body: JSON.stringify({ method, params: [params] }),
  });
  const j = await res.json();
  if (j.result && j.result.error) {
    throw new Error(method + ': ' + JSON.stringify(j.result));
  }
  return j.result;
}

async function main() {
  if (!args.wasm) throw new Error('--wasm <file> is required');
  if (!args['key-file']) throw new Error('--key-file <file> is required');
  if (!args['namespace-string'] && !args.namespace) {
    throw new Error('--namespace-string <text> or --namespace <64-hex> is required');
  }
  const onList = (args.on || 'Payment').split(',').map((s) => s.trim()).filter(Boolean);
  const fireTts = onList.map((name) => {
    if (/^\d+$/.test(name)) return parseInt(name, 10);
    const tt = NAME_TO_TT[name];
    if (tt === undefined || tt < 0) throw new Error(`unknown transaction type name: ${name}`);
    return tt;
  });

  const wasmHex = fs.readFileSync(args.wasm).toString('hex').toUpperCase();
  const namespace = args.namespace
    ? args.namespace.toUpperCase()
    : crypto.createHash('sha256').update(args['namespace-string']).digest('hex').toUpperCase();
  const hookOn = computeHookOn(fireTts);

  const wallet = Wallet.fromSeed(readSeed(args['key-file']));
  console.log('network: Xahau TESTNET (NetworkID 21338) — testnet only');
  console.log('account:', wallet.address);
  console.log('CreateCode bytes:', wasmHex.length / 2);
  console.log('HookOn (computed):', hookOn, 'fires on tt', fireTts.join(','));

  const hook = {
    CreateCode: wasmHex,
    HookOn: hookOn,
    HookNamespace: namespace,
    HookApiVersion: 0,
  };
  if (args.collect) hook.Flags = 4; // hsfCOLLECT — pair with AccountSet SetFlag 11 + a CronSet for Cron hooks

  const seqInfo = await rpc('account_info', { account: wallet.address, ledger_index: 'current' });
  const li = (await rpc('server_info', {})).info.validated_ledger.seq;
  const feeInfo = await rpc('fee', {});
  const openFee = parseInt(feeInfo.drops.open_ledger_fee, 10);
  const tx = {
    TransactionType: 'SetHook',
    Account: wallet.address,
    Hooks: [{ Hook: hook }],
    Fee: args.fee || String(Math.max(openFee, 2000000)),
    Sequence: seqInfo.account_data.Sequence,
    LastLedgerSequence: li + 30,
    NetworkID: TESTNET_NETWORK_ID,
  };
  const signed = wallet.sign(tx);
  const sub = await rpc('submit', { tx_blob: signed.tx_blob });
  console.log('submit engine_result:', sub.engine_result, 'hash:', signed.hash);
  for (let i = 0; i < 40; i++) {
    try {
      const r = await rpc('tx', { transaction: signed.hash });
      if (r.validated) {
        console.log('validated:', r.meta.TransactionResult, 'ledger:', r.ledger_index);
        console.log(JSON.stringify({ hash: signed.hash, result: r.meta.TransactionResult }));
        return;
      }
    } catch (e) { /* not yet */ }
    await new Promise((res) => setTimeout(res, 2000));
  }
  throw new Error('tx not validated in time: ' + signed.hash);
}

main().catch((e) => { console.error('ERROR:', e.message || e); process.exit(1); });
