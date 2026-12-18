"use client"

import 'react-dropdown/style.css';

import { useMemo } from "react";
import Dropdown, { Option } from 'react-dropdown';

import Input from "./Input";

// Values of the two special options. They cannot clash with a wallet name typed by a user in any realistic case.
const NO_WALLET = "__no_wallet__"
const NEW_WALLET = "__new_wallet__"

export interface WalletChoice {
    selected: string;
    newName: string;
}

export const noWalletChoice: WalletChoice = { selected: NO_WALLET, newName: "" }

export function walletChoiceFor(wallet?: string): WalletChoice {
    return wallet ? { selected: wallet, newName: "" } : noWalletChoice
}

// the wallet to be saved in the `wallet` label, or undefined if the label should be unset
export function walletFromChoice(choice: WalletChoice): string | undefined {
    if (choice.selected === NO_WALLET) return undefined
    if (choice.selected === NEW_WALLET) return choice.newName.trim() || undefined
    return choice.selected
}

interface WalletSelectProps {
    wallets: string[];
    choice: WalletChoice;
    onChange: (choice: WalletChoice) => void;
}

export default function WalletSelect({ wallets, choice, onChange }: WalletSelectProps) {

    const options: Option[] = useMemo(() => {
        // keep the currently selected wallet selectable even if the list was not fetched yet
        const names = choice.selected !== NO_WALLET && choice.selected !== NEW_WALLET && !wallets.includes(choice.selected)
            ? [...wallets, choice.selected]
            : wallets
        return [
            { value: NO_WALLET, label: "(none)" },
            ...names.map(name => ({ value: name, label: name })),
            { value: NEW_WALLET, label: "+ New wallet…" }
        ]
    }, [wallets, choice.selected])

    const selectedOption = options.find(option => option.value === choice.selected)

    return <>
        <Dropdown
            options={options}
            value={selectedOption}
            onChange={option => onChange({ selected: option.value, newName: choice.newName })}
            placeholder="Select an option"
        />
        {choice.selected === NEW_WALLET &&
            <Input
                type="text"
                placeholder="New wallet name"
                value={choice.newName}
                onChange={e => onChange({ selected: NEW_WALLET, newName: e.target.value })}
            />}
    </>
}
