"use client";

import { Chart as ChartJS, BarElement, Tooltip, Legend, CategoryScale, LinearScale } from 'chart.js'
import { Bar } from "react-chartjs-2";

import { Colors } from "@/app/colors";
import EmptyState from "@/components/elements/EmptyState";

ChartJS.register(BarElement, Tooltip, Legend, CategoryScale, LinearScale);

interface BarChartProps {
    x?: string[];
    y?: number[];
    seriesName?: string;
}

export default function BarChart({ x, y, seriesName }: BarChartProps) {

    if (!x?.length || !y?.length) return <EmptyState />;

    const barColors = y.map(v => (v >= 0 ? Colors.Green : Colors.Red));

    const barChartData = {
        labels: x,
        datasets: [{
            label: seriesName,
            data: y,
            backgroundColor: barColors,
            borderColor: barColors,
        }]
    };

    return (
        <div style={{ height: "600px", width: "100%" }}>
            <Bar
                data={barChartData}
                options={{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        datalabels: {
                            display: false
                        },
                        legend: {
                            display: true,
                            position: "top",
                        }
                    }
                }}
            />
        </div>
    );
}
